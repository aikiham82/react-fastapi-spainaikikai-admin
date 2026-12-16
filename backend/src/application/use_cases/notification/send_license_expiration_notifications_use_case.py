"""Use case for sending license expiration notifications."""
import asyncio
from collections import defaultdict
from datetime import date, datetime, timedelta
from html import escape
from typing import Dict, List, Optional, Tuple
import logging

from src.application.ports.club_repository import ClubRepositoryPort
from src.application.ports.email_service import EmailMessage, EmailServicePort
from src.application.ports.license_repository import LicenseRepositoryPort
from src.application.ports.member_repository import MemberRepositoryPort
from src.application.ports.repositories import UserRepositoryPort
from src.domain.entities.license import License, LicenseStatus
from src.domain.entities.member import Member
from src.domain.entities.user import User

logger = logging.getLogger(__name__)

NO_CLUB = "sin club"


class SendLicenseExpirationNotificationsUseCase:
    """Send each club's admins one digest of its licences expiring in 30, 15 and 7 days.

    Club admins pay the licences, so members are never emailed. A club with no admin
    holding an active account sends its digest to the super admin.
    """

    def __init__(
        self,
        license_repository: LicenseRepositoryPort,
        member_repository: MemberRepositoryPort,
        user_repository: UserRepositoryPort,
        club_repository: ClubRepositoryPort,
        email_service: EmailServicePort,
    ):
        self.license_repository = license_repository
        self.member_repository = member_repository
        self.user_repository = user_repository
        self.club_repository = club_repository
        self.email_service = email_service
        self.notification_days = [30, 15, 7]

    async def execute(self) -> dict:
        results = {
            "checked_at": datetime.utcnow().isoformat(),
            "notifications_sent": 0,
            "errors": [],
            "details": [],
        }
        licenses, members, users, clubs = await asyncio.gather(
            self.license_repository.find_all(),
            self.member_repository.find_all(),
            self.user_repository.find_all(),
            self.club_repository.find_all(),
        )
        members_by_id = {m.id: m for m in members}
        club_names = {club.id: club.name for club in clubs}
        active_licenses = [
            lic for lic in licenses
            if lic.status == LicenseStatus.ACTIVE and lic.expiration_date and lic.member_id
        ]
        latest_expiry = self._latest_expiry_by_member(active_licenses)
        admin_emails, super_admin_emails = self._recipient_lookup(members_by_id, users)
        today = datetime.utcnow().date()

        for days_before in self.notification_days:
            by_club = self._expiring_by_club(
                active_licenses, latest_expiry, members_by_id, today + timedelta(days=days_before)
            )
            for club_id, club_licenses in by_club.items():
                recipients = (admin_emails.get(club_id) if club_id else None) or super_admin_emails
                await self._notify_club(
                    results, club_id, club_names.get(club_id, NO_CLUB),
                    club_licenses, members_by_id, recipients, days_before,
                )

        logger.info(
            f"License expiration notification job completed. "
            f"Sent: {results['notifications_sent']}, Errors: {len(results['errors'])}"
        )
        return results

    @staticmethod
    def _latest_expiry_by_member(active_licenses: List[License]) -> Dict[str, datetime]:
        latest: Dict[str, datetime] = {}
        for lic in active_licenses:
            latest[lic.member_id] = max(lic.expiration_date, latest.get(lic.member_id, lic.expiration_date))
        return latest

    @staticmethod
    def _expiring_by_club(
        active_licenses: List[License], latest_expiry: Dict[str, datetime],
        members: Dict[str, Member], target_date: date,
    ) -> Dict[Optional[str], List[License]]:
        by_club: Dict[Optional[str], List[License]] = defaultdict(list)
        for lic in active_licenses:
            member = members.get(lic.member_id)
            if (
                member
                and member.is_active
                and lic.expiration_date.date() == target_date
                and latest_expiry[lic.member_id] == lic.expiration_date
            ):
                by_club[member.club_id].append(lic)
        return by_club

    @staticmethod
    def _recipient_lookup(
        members: Dict[str, Member], users: List[User]
    ) -> Tuple[Dict[str, List[str]], List[str]]:
        admin_emails: Dict[str, List[str]] = defaultdict(list)
        super_admin_emails: List[str] = []
        for user in users:
            if not user.is_active:
                continue
            if user.is_super_admin:
                super_admin_emails.append(user.email)
            member = members.get(user.member_id)
            if member and member.club_id and member.is_club_admin and member.is_active:
                if user.email not in admin_emails[member.club_id]:
                    admin_emails[member.club_id].append(user.email)
        return admin_emails, super_admin_emails

    async def _notify_club(
        self, results: dict, club_id: Optional[str], club_name: str, club_licenses: List[License],
        members: Dict[str, Member], recipients: List[str], days_before: int,
    ) -> None:
        detail = {"club_id": club_id, "licenses": len(club_licenses), "days_until_expiry": days_before}
        error = "no club admin account and no active super admin" if not recipients else None
        if recipients:
            try:
                delivered = await self.email_service.send_email(EmailMessage(
                    to=recipients,
                    subject=self._subject(club_name, len(club_licenses), days_before),
                    body_html=self._body(club_name, club_licenses, members, days_before),
                ))
                error = None if delivered else "email service did not deliver it"
            except Exception as e:
                error = str(e)
        if error:
            error_msg = f"Failed to send expiration digest for club {club_id}: {error}"
            logger.error(error_msg)
            results["errors"].append(error_msg)
            results["details"].append({**detail, "status": "failed", "error": error})
            return
        results["notifications_sent"] += 1
        results["details"].append({**detail, "status": "sent"})
        logger.info(
            f"Sent {days_before}-day expiration digest for club {club_id}: "
            f"{len(club_licenses)} licences, {len(recipients)} recipients"
        )

    @staticmethod
    def _urgency(days_before: int) -> Tuple[str, str]:
        if days_before <= 7:
            return "URGENTE: ", "urgent"
        if days_before <= 15:
            return "AVISO: ", "warning"
        return "", "info"

    def _subject(self, club_name: str, count: int, days_before: int) -> str:
        prefix, _ = self._urgency(days_before)
        licences = "1 licencia caduca" if count == 1 else f"{count} licencias caducan"
        return f"{prefix}{licences} en {days_before} días - {club_name}"

    def _body(self, club_name: str, club_licenses: List[License], members: Dict[str, Member], days_before: int) -> str:
        _, urgency_class = self._urgency(days_before)
        ordered = sorted(club_licenses, key=lambda lic: members[lic.member_id].get_full_name().lower())
        rows = "".join(
            f"<tr><td>{escape(members[lic.member_id].get_full_name())}</td>"
            f"<td>{escape(lic.license_number or '')}</td>"
            f"<td>{escape(lic.grade or '')}</td>"
            f"<td>{lic.expiration_date.strftime('%d/%m/%Y')}</td></tr>"
            for lic in ordered
        )
        return f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: #1e3a5f; color: white; padding: 20px; text-align: center; }}
        .content {{ padding: 30px; background: #f9f9f9; }}
        .urgent {{ background: #fee2e2; border-left: 4px solid #ef4444; padding: 15px; margin: 20px 0; }}
        .warning {{ background: #fef3c7; border-left: 4px solid #f59e0b; padding: 15px; margin: 20px 0; }}
        .info {{ background: #dbeafe; border-left: 4px solid #3b82f6; padding: 15px; margin: 20px 0; }}
        table {{ width: 100%; border-collapse: collapse; background: white; }}
        th, td {{ text-align: left; padding: 8px; border-bottom: 1px solid #e5e7eb; }}
        .footer {{ text-align: center; padding: 20px; color: #666; font-size: 12px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Spain Aikikai</h1>
        </div>
        <div class="content">
            <p>Hola,</p>

            <div class="{urgency_class}">
                <strong>Estas licencias del club {escape(club_name)} caducan en {days_before} días.</strong>
            </div>

            <table>
                <tr><th>Socio</th><th>Licencia</th><th>Grado</th><th>Caduca</th></tr>
                {rows}
            </table>

            <p>Puedes renovarlas desde el panel de gestión de Spain Aikikai.</p>

            <p>Si ya las has renovado, puedes ignorar este mensaje.</p>

            <p>Saludos cordiales,<br>
            Equipo de Spain Aikikai</p>
        </div>
        <div class="footer">
            <p>Este es un mensaje automático. Por favor, no responda a este correo.</p>
            <p>&copy; {datetime.utcnow().year} Spain Aikikai. Todos los derechos reservados.</p>
        </div>
    </div>
</body>
</html>
"""
