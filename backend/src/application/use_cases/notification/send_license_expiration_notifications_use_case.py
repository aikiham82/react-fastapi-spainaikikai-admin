"""Use case for sending license expiration notifications."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from html import escape
from typing import Dict, List, Optional
import logging

from src.application.ports.club_repository import ClubRepositoryPort
from src.application.ports.email_service import EmailMessage, EmailServicePort
from src.application.ports.license_repository import LicenseRepositoryPort
from src.application.ports.member_repository import MemberRepositoryPort
from src.application.ports.repositories import UserRepositoryPort
from src.domain.entities.license import License, LicenseStatus
from src.domain.entities.member import ClubRole, Member, MemberStatus
from src.domain.entities.user import GlobalRole, User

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
        licenses = await self.license_repository.find_all()
        members = {m.id: m for m in await self.member_repository.find_all()}
        users = await self.user_repository.find_all()
        today = datetime.utcnow().date()

        for days_before in self.notification_days:
            by_club = self._expiring_by_club(licenses, members, today + timedelta(days=days_before))
            if not by_club:
                continue
            club_names = await self._club_names(list(by_club))
            for club_id, club_licenses in by_club.items():
                await self._notify_club(
                    results, club_id, club_names.get(club_id, NO_CLUB),
                    club_licenses, members, users, days_before,
                )

        logger.info(
            f"License expiration notification job completed. "
            f"Sent: {results['notifications_sent']}, Errors: {len(results['errors'])}"
        )
        return results

    def _expiring_by_club(
        self, licenses: List[License], members: Dict[str, Member], target_date: date
    ) -> Dict[Optional[str], List[License]]:
        latest_expiry: Dict[str, datetime] = {}
        for license in licenses:
            if license.expiration_date and license.member_id:
                current = latest_expiry.get(license.member_id)
                if current is None or license.expiration_date > current:
                    latest_expiry[license.member_id] = license.expiration_date

        by_club: Dict[Optional[str], List[License]] = defaultdict(list)
        for license in licenses:
            member = members.get(license.member_id)
            if (
                member
                and member.status == MemberStatus.ACTIVE
                and license.status == LicenseStatus.ACTIVE
                and license.expiration_date
                and license.expiration_date.date() == target_date
                and latest_expiry[license.member_id] == license.expiration_date
            ):
                by_club[member.club_id].append(license)
        return by_club

    async def _club_names(self, club_ids: List[Optional[str]]) -> Dict[str, str]:
        clubs = await self.club_repository.find_by_ids([c for c in club_ids if c])
        return {club.id: club.name for club in clubs}

    async def _notify_club(
        self, results: dict, club_id: Optional[str], club_name: str,
        club_licenses: List[License], members: Dict[str, Member], users: List[User], days_before: int,
    ) -> None:
        detail = {"club_id": club_id, "licenses": len(club_licenses), "days_until_expiry": days_before}
        recipients = self._recipients(club_id, members, users)
        if not recipients:
            error_msg = f"No recipient for club {club_id}: no club admin account and no active super admin"
            logger.error(error_msg)
            results["errors"].append(error_msg)
            results["details"].append({**detail, "status": "failed", "error": "no recipient"})
            return
        try:
            await self.email_service.send_email(EmailMessage(
                to=recipients,
                subject=self._subject(club_name, len(club_licenses), days_before),
                body_html=self._body(club_name, club_licenses, members, days_before),
            ))
        except Exception as e:
            error_msg = f"Failed to send expiration digest for club {club_id}: {e}"
            logger.error(error_msg)
            results["errors"].append(error_msg)
            results["details"].append({**detail, "status": "failed", "error": str(e)})
            return
        results["notifications_sent"] += 1
        results["details"].append({**detail, "status": "sent"})
        logger.info(
            f"Sent {days_before}-day expiration digest for club {club_id}: "
            f"{len(club_licenses)} licences, {len(recipients)} recipients"
        )

    def _recipients(self, club_id: Optional[str], members: Dict[str, Member], users: List[User]) -> List[str]:
        admins = [
            user.email for user in users
            if user.is_active
            and (member := members.get(user.member_id))
            and member.club_id == club_id
            and member.club_role == ClubRole.ADMIN
        ]
        if admins and club_id:
            return admins
        return [user.email for user in users if user.is_active and user.global_role == GlobalRole.SUPER_ADMIN]

    def _subject(self, club_name: str, count: int, days_before: int) -> str:
        if days_before <= 7:
            urgency = "URGENTE: "
        elif days_before <= 15:
            urgency = "AVISO: "
        else:
            urgency = ""
        licences = "1 licencia caduca" if count == 1 else f"{count} licencias caducan"
        return f"{urgency}{licences} en {days_before} días - {club_name}"

    def _body(self, club_name: str, club_licenses: List[License], members: Dict[str, Member], days_before: int) -> str:
        urgency_class = "urgent" if days_before <= 7 else "warning" if days_before <= 15 else "info"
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
