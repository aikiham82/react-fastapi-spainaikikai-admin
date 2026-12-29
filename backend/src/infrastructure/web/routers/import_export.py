"""Import/Export routes."""

import re
from typing import Optional
from io import BytesIO
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import StreamingResponse
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from pydantic import TypeAdapter

from src.infrastructure.web.dto.import_export_dto import (
    ImportMembersRequest,
    ImportMembersResponse,
    ImportLicensesRequest,
    ImportInsurancesRequest,
    ImportPaymentsRequest
)
from src.infrastructure.web.dto.member_payment_dto import MAX_CONCEPT_LENGTH
from src.infrastructure.web.dto.money import Money
from src.infrastructure.web.dependencies import (
    get_all_members_use_case,
    get_create_member_use_case,
    get_update_member_use_case,
    get_all_licenses_use_case,
    get_all_insurances_use_case,
    get_create_license_use_case,
    get_update_license_use_case,
    get_create_insurance_use_case,
    get_update_insurance_use_case,
    get_member_repository,
    get_license_repository,
    get_insurance_repository,
    get_member_payment_repository,
    get_payment_repository,
    get_club_repository
)
from src.infrastructure.web.dependencies import get_auth_context
from src.infrastructure.web.authorization import AuthContext, get_club_filter_ctx, require_club_access, require_super_admin
from src.infrastructure.web.routers.members import member_status_rows
from src.application.use_cases.member_payment.line_payments import line_payments_for
from src.domain.entities.license import LicenseStatus, TechnicalGrade, InstructorCategory, AgeCategory
from src.domain.entities.insurance import Insurance, InsuranceType, InsuranceStatus
from src.domain.entities.member_payment import (
    PAYMENT_TYPE_LABELS,
    MemberPayment,
    MemberPaymentStatus,
    MemberPaymentType,
)

router = APIRouter(prefix="/import-export", tags=["import-export"])

IMPORT_OTHER_CLUB_ERROR = "No puedes importar miembros en otro club"


def _parse_date(value) -> Optional[datetime]:
    """Parse a date value from Excel data, supporting multiple formats."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y']:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
    return None


_MADRID = ZoneInfo("Europe/Madrid")


def _madrid_date(value: Optional[datetime]) -> Optional[date]:
    return value.replace(tzinfo=timezone.utc).astimezone(_MADRID).date() if value else None


SPAIN_NAMES = {'españa', 'espana', 'spain'}


_MONEY = TypeAdapter(Money)


def _money(value) -> float:
    return _MONEY.validate_python(float(str(value).replace(',', '.')))


def _cell_text(value) -> str:
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _postal_code_text(value, country: str) -> str:
    text = _cell_text(value)
    is_spanish_code_without_leading_zero = len(text) == 4 and text.isdigit() and country.lower() in SPAIN_NAMES
    return text.zfill(5) if is_spanish_code_without_leading_zero else text


def _club_name_key(name: str) -> str:
    return ' '.join(name.split()).lower()


async def _club_names_by_id(club_repo) -> dict:
    return {club.id: club.name for club in await club_repo.find_all()}


async def _club_ids_by_name(club_repo) -> dict:
    club_ids = {}
    for club in await club_repo.find_all():
        club_ids.setdefault(_club_name_key(club.name), []).append(club.id)
    return club_ids


@router.post("/members/import", response_model=ImportMembersResponse)
async def import_members(
    request: ImportMembersRequest,
    create_member_use_case=Depends(get_create_member_use_case),
    update_member_use_case=Depends(get_update_member_use_case),
    member_repo=Depends(get_member_repository),
    club_repo=Depends(get_club_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Import members from Excel data. Supports 'create' and 'upsert' modes."""
    if not ctx.is_super_admin:
        require_club_access(ctx, ctx.club_id)

    club_ids_by_name = await _club_ids_by_name(club_repo) if ctx.is_super_admin else {}

    imported = 0
    updated = 0
    failed = 0
    errors = []
    is_upsert = request.mode == "upsert"

    for idx, row in enumerate(request.members):
        try:
            # Map Excel column names to entity fields
            first_name = _cell_text(row.get('first_name') or row.get('Nombre') or row.get('nombre'))
            email = _cell_text(row.get('email') or row.get('Email') or row.get('EMAIL'))
            last_name = _cell_text(row.get('last_name') or row.get('Apellidos') or row.get('apellidos'))
            dni = _cell_text(row.get('dni') or row.get('DNI') or row.get('Dni'))
            phone = _cell_text(row.get('phone') or row.get('Teléfono') or row.get('telefono'))
            address = _cell_text(row.get('address') or row.get('Dirección') or row.get('direccion'))
            city = _cell_text(row.get('city') or row.get('Ciudad') or row.get('ciudad'))
            province = _cell_text(row.get('province') or row.get('Provincia') or row.get('provincia'))
            country = _cell_text(row.get('country') or row.get('País') or row.get('pais')) or 'España'
            postal_code = _postal_code_text(
                row.get('postal_code') or row.get('Código Postal') or row.get('codigo_postal'), country
            )
            club_id = _cell_text(row.get('club_id') or row.get('Club ID')) or None
            club_name = _cell_text(row.get('Club'))
            if ctx.is_super_admin and not club_id and club_name:
                matching_club_ids = club_ids_by_name.get(_club_name_key(club_name), [])
                if len(matching_club_ids) != 1:
                    reason = "Club no encontrado:" if not matching_club_ids else "Hay varios clubes llamados"
                    errors.append(f"Fila {idx + 1}: {reason} {club_name}")
                    failed += 1
                    continue
                club_id = matching_club_ids[0]
            birth_date_str = row.get('birth_date') or row.get('Fecha Nacimiento') or row.get('fecha_nacimiento') or None

            if not ctx.is_super_admin:
                if club_id and club_id != ctx.club_id:
                    errors.append(f"Fila {idx + 1}: {IMPORT_OTHER_CLUB_ERROR}")
                    failed += 1
                    continue
                club_id = ctx.club_id

            birth_date = None
            if birth_date_str:
                try:
                    if isinstance(birth_date_str, datetime):
                        birth_date = birth_date_str
                    elif isinstance(birth_date_str, str):
                        for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y']:
                            try:
                                birth_date = datetime.strptime(birth_date_str, fmt)
                                break
                            except ValueError:
                                continue
                except Exception:
                    pass

            # In upsert mode, try to find existing member by ID, DNI or email
            if is_upsert:
                existing = None
                member_id = row.get('id') or row.get('ID') or row.get('Id') or ''
                if member_id:
                    existing = await member_repo.find_by_id(str(member_id))
                if not existing and dni:
                    existing = await member_repo.find_by_dni(dni)
                if not existing and email:
                    existing = await member_repo.find_by_email(email)

                if existing and not ctx.is_super_admin and existing.club_id != ctx.club_id:
                    errors.append(f"Fila {idx + 1}: {IMPORT_OTHER_CLUB_ERROR}")
                    failed += 1
                    continue

                if existing:
                    update_fields = {}
                    if first_name:
                        update_fields['first_name'] = first_name
                    if last_name:
                        update_fields['last_name'] = last_name
                    if dni:
                        update_fields['dni'] = dni
                    if email:
                        update_fields['email'] = email
                    if phone:
                        update_fields['phone'] = phone
                    if address:
                        update_fields['address'] = address
                    if city:
                        update_fields['city'] = city
                    if province:
                        update_fields['province'] = province
                    if postal_code:
                        update_fields['postal_code'] = postal_code
                    if country:
                        update_fields['country'] = country
                    if club_id:
                        update_fields['club_id'] = club_id
                    if birth_date:
                        update_fields['birth_date'] = birth_date

                    if update_fields:
                        await update_member_use_case.execute(
                            member_id=existing.id,
                            **update_fields
                        )
                    updated += 1
                    continue

            # For create mode, name and email are required
            if not first_name or not email:
                errors.append(f"Fila {idx + 1}: Nombre y email son obligatorios")
                failed += 1
                continue

            await create_member_use_case.execute(
                first_name=first_name,
                last_name=last_name,
                dni=dni,
                email=email,
                phone=phone,
                address=address,
                city=city,
                province=province,
                postal_code=postal_code,
                country=country,
                club_id=club_id,
                birth_date=birth_date
            )
            imported += 1

        except Exception as e:
            failed += 1
            errors.append(f"Fila {idx + 1}: {str(e)}")

    return ImportMembersResponse(
        success=failed == 0,
        imported=imported,
        updated=updated,
        failed=failed,
        errors=errors
    )


def _parse_columns(columns: Optional[str]) -> Optional[list]:
    """Parse comma-separated column keys into a list."""
    if not columns:
        return None
    return [c.strip() for c in columns.split(',') if c.strip()]


def _split_last_name(last_name: str) -> tuple:
    """Split 'García López' into ('García', 'López'). Single surname → (surname, '')."""
    parts = (last_name or '').strip().split(' ', 1)
    return (parts[0], parts[1] if len(parts) > 1 else '')


_NOT_STORABLE_IN_XLSX = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _storable_in_excel(value):
    return _NOT_STORABLE_IN_XLSX.sub(" ", value) if isinstance(value, str) else value


def _build_excel(title: str, column_registry: list, data_rows: list, columns: Optional[str] = None):
    """Build an Excel workbook using column registry and optional column filter.

    column_registry: list of (key, header_label, value_extractor_fn) tuples
    data_rows: list of data objects to iterate over
    columns: optional comma-separated column keys to include
    """
    selected_keys = _parse_columns(columns)
    if selected_keys:
        registry = [(k, h, fn) for k, h, fn in column_registry if k in selected_keys]
    else:
        registry = column_registry

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4A5568", end_color="4A5568", fill_type="solid")

    for col_idx, (_, header, _) in enumerate(registry, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for row_idx, item in enumerate(data_rows, 2):
        for col_idx, (_, _, extractor) in enumerate(registry, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=_storable_in_excel(extractor(item)))
            if cell.data_type in ("f", "e"):
                cell.data_type = "s"
            elif cell.is_date:
                cell.number_format = "dd/mm/yyyy"

    for col in ws.columns:
        max_length = 0
        column_letter = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        ws.column_dimensions[column_letter].width = min(max_length + 2, 50)

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output


# --- Column registries ---

def _members_columns(club_names: dict) -> list:
    return [
        ("id", "ID", lambda m: m.id),
        ("first_name", "Nombre", lambda m: m.first_name),
        ("last_name_1", "1er Apellido", lambda m: _split_last_name(m.last_name)[0]),
        ("last_name_2", "2do Apellido", lambda m: _split_last_name(m.last_name)[1]),
        ("dni", "DNI", lambda m: '' if not m.dni or m.dni == 'null' else m.dni),
        ("email", "Email", lambda m: m.email),
        ("phone", "Teléfono", lambda m: m.phone or ''),
        ("birth_date", "Fecha Nacimiento", lambda m: m.birth_date.strftime('%d/%m/%Y') if m.birth_date else ''),
        ("address", "Dirección", lambda m: m.address or ''),
        ("city", "Ciudad", lambda m: m.city or ''),
        ("province", "Provincia", lambda m: m.province or ''),
        ("postal_code", "Código Postal", lambda m: m.postal_code or ''),
        ("country", "País", lambda m: m.country or ''),
        ("club_id", "Club", lambda m: club_names.get(m.club_id, '')),
        ("status", "Estado", lambda m: m.status.value if m.status else ''),
        ("created_at", "Fecha Creación", lambda m: m.created_at.strftime('%d/%m/%Y %H:%M') if m.created_at else ''),
    ]


LICENCE_LABELS = {"active": "Vigente", "expired": "Caducada", "revoked": "Anulada", "pending": "Pendiente"}
INSURANCE_LABELS = {"active": "Vigente", "expired": "Caducado", "cancelled": "Anulado", "pending": "Pendiente"}


def _insurance_label(summary, kind: str) -> str:
    if not summary or not getattr(summary, f"has_{kind}"):
        return "Sin seguro"
    return INSURANCE_LABELS.get(getattr(summary, f"{kind}_status"), "Sin seguro")


def _status_board_columns(payment_year: int) -> list:
    return [
        ("first_name", "Nombre", lambda r: r.first_name),
        ("last_name_1", "1er Apellido", lambda r: _split_last_name(r.last_name)[0]),
        ("last_name_2", "2do Apellido", lambda r: _split_last_name(r.last_name)[1]),
        ("club", "Club", lambda r: r.club_name or ''),
        ("license_paid", f"Licencia {payment_year} pagada", lambda r: "Sí" if r.license_paid else "No"),
        ("member_status", "Miembro", lambda r: "Activo" if r.member_status == "active" else "De baja"),
        ("license", "Licencia", lambda r: LICENCE_LABELS.get(r.license_summary.status, "Sin licencia") if r.license_summary else "Sin licencia"),
        ("accident", "Accidentes", lambda r: _insurance_label(r.insurance_summary, "accident")),
        ("rc", "RC", lambda r: _insurance_label(r.insurance_summary, "rc")),
    ]


@router.get("/members/status-board/export")
async def export_member_status_board(
    payment_year: int = Query(..., ge=1900, le=2100),
    get_all_use_case=Depends(get_all_members_use_case),
    license_repo=Depends(get_license_repository),
    insurance_repo=Depends(get_insurance_repository),
    club_repo=Depends(get_club_repository),
    member_payment_repo=Depends(get_member_payment_repository),
    ctx: AuthContext = Depends(get_auth_context),
):
    """The member status board as Excel, one row per member. Super admin only."""
    require_super_admin(ctx)
    rows = await member_status_rows(
        payment_year, get_all_use_case, license_repo, insurance_repo, club_repo, member_payment_repo
    )
    rows.sort(key=lambda r: (r.first_name.lower(), r.last_name.lower()))
    output = _build_excel("Estado de socios", _status_board_columns(payment_year), rows)
    filename = f"estado_socios_{payment_year}_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/members/export")
async def export_members(
    club_id: Optional[str] = Query(None),
    columns: Optional[str] = Query(None, description="Comma-separated column keys to include"),
    get_all_use_case=Depends(get_all_members_use_case),
    club_repo=Depends(get_club_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Export members to Excel file. No limit — exports all matching members."""
    effective_club_id = get_club_filter_ctx(ctx)
    if effective_club_id is not None:
        members = await get_all_use_case.execute(0, effective_club_id)
    elif club_id:
        members = await get_all_use_case.execute(0, club_id)
    else:
        members = await get_all_use_case.execute(0, None)

    output = _build_excel("Miembros", _members_columns(await _club_names_by_id(club_repo)), members, columns)
    filename = f"miembros_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/licenses/export")
async def export_licenses(
    club_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    technical_grade: Optional[str] = Query(None),
    age_category: Optional[str] = Query(None),
    columns: Optional[str] = Query(None, description="Comma-separated column keys to include"),
    get_all_use_case=Depends(get_all_licenses_use_case),
    member_repo=Depends(get_member_repository),
    club_repo=Depends(get_club_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Export licenses to Excel file. No limit — exports all. Super admin only."""
    if not ctx.is_super_admin:
        raise HTTPException(
            status_code=403,
            detail="Solo los super administradores pueden exportar licencias"
        )

    licenses = await get_all_use_case.execute(limit=0, club_id=club_id)

    if status:
        try:
            status_enum = LicenseStatus(status)
            licenses = [lic for lic in licenses if lic.status == status_enum]
        except ValueError:
            pass

    if technical_grade:
        try:
            grade_enum = TechnicalGrade(technical_grade)
            licenses = [lic for lic in licenses if lic.technical_grade == grade_enum]
        except ValueError:
            pass

    if age_category:
        try:
            age_enum = AgeCategory(age_category)
            licenses = [lic for lic in licenses if lic.age_category == age_enum]
        except ValueError:
            pass

    member_ids = list(set([lic.member_id for lic in licenses if lic.member_id]))
    member_map = {}
    for mid in member_ids:
        member = await member_repo.find_by_id(mid)
        if member:
            member_map[mid] = member
    club_names = await _club_names_by_id(club_repo)

    def _make_lic_row(lic):
        member = member_map.get(lic.member_id)
        member_dni = (member.dni if member else '') or ''
        return type('Row', (), {
            'license_number': lic.license_number,
            'first_name': member.first_name if member else '',
            'last_name_1': _split_last_name(member.last_name if member else '')[0],
            'last_name_2': _split_last_name(member.last_name if member else '')[1],
            'dni': '' if member_dni == 'null' else member_dni,
            'club': club_names.get(member.club_id, '') if member else '',
            'technical_grade': lic.technical_grade.value if lic.technical_grade else '',
            'instructor_category': lic.instructor_category.value if lic.instructor_category else '',
            'age_category': lic.age_category.value if lic.age_category else '',
            'status': lic.status.value if lic.status else '',
            'issue_date': lic.issue_date.strftime('%d/%m/%Y') if lic.issue_date else '',
            'expiration_date': lic.expiration_date.strftime('%d/%m/%Y') if lic.expiration_date else '',
            'is_renewed': 'Sí' if lic.is_renewed else 'No',
        })()

    rows = [_make_lic_row(lic) for lic in licenses]

    registry = [
        ("license_number", "Nº Licencia", lambda r: r.license_number),
        ("first_name", "Nombre", lambda r: r.first_name),
        ("last_name_1", "1er Apellido", lambda r: r.last_name_1),
        ("last_name_2", "2do Apellido", lambda r: r.last_name_2),
        ("dni", "DNI", lambda r: r.dni),
        ("club", "Club", lambda r: r.club),
        ("technical_grade", "Grado Técnico", lambda r: r.technical_grade),
        ("instructor_category", "Cat. Instructor", lambda r: r.instructor_category),
        ("age_category", "Cat. Edad", lambda r: r.age_category),
        ("status", "Estado", lambda r: r.status),
        ("issue_date", "Fecha Emisión", lambda r: r.issue_date),
        ("expiration_date", "Fecha Expiración", lambda r: r.expiration_date),
        ("is_renewed", "Renovada", lambda r: r.is_renewed),
    ]

    output = _build_excel("Licencias", registry, rows, columns)
    filename = f"licencias_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/insurances/export")
async def export_insurances(
    club_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    insurance_type: Optional[str] = Query(None),
    columns: Optional[str] = Query(None, description="Comma-separated column keys to include"),
    get_all_use_case=Depends(get_all_insurances_use_case),
    member_repo=Depends(get_member_repository),
    club_repo=Depends(get_club_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Export insurances to Excel file. No limit — exports all. Super admin only."""
    if not ctx.is_super_admin:
        raise HTTPException(
            status_code=403,
            detail="Solo los super administradores pueden exportar seguros"
        )

    insurances = await get_all_use_case.execute(limit=0, club_id=club_id)

    if status:
        try:
            status_enum = InsuranceStatus(status)
            insurances = [ins for ins in insurances if ins.effective_status == status_enum]
        except ValueError:
            pass

    if insurance_type:
        try:
            type_enum = InsuranceType(insurance_type)
            insurances = [ins for ins in insurances if ins.insurance_type == type_enum]
        except ValueError:
            pass

    member_ids = list(set([ins.member_id for ins in insurances if ins.member_id]))
    member_map = {}
    for mid in member_ids:
        member = await member_repo.find_by_id(mid)
        if member:
            member_map[mid] = member
    club_names = await _club_names_by_id(club_repo)

    def _make_ins_row(ins):
        member = member_map.get(ins.member_id)
        member_dni = (member.dni if member else '') or ''
        return type('Row', (), {
            'policy_number': ins.policy_number,
            'first_name': member.first_name if member else '',
            'last_name_1': _split_last_name(member.last_name if member else '')[0],
            'last_name_2': _split_last_name(member.last_name if member else '')[1],
            'dni': '' if member_dni == 'null' else member_dni,
            'birth_date': member.birth_date.strftime('%d/%m/%Y') if member and member.birth_date else '',
            'club': club_names.get(member.club_id, '') if member else '',
            'insurance_type': ins.insurance_type.value if ins.insurance_type else '',
            'insurance_company': ins.insurance_company or '',
            'coverage_amount': str(ins.coverage_amount) if ins.coverage_amount else '',
            'status': ins.effective_status.value,
            'issue_date': _madrid_date(ins.created_at),
            'start_date': ins.start_date.strftime('%d/%m/%Y') if ins.start_date else '',
            'end_date': ins.end_date.strftime('%d/%m/%Y') if ins.end_date else '',
        })()

    newest_first = sorted(insurances, key=lambda ins: ins.created_at, reverse=True)
    rows = [_make_ins_row(ins) for ins in newest_first]

    registry = [
        ("policy_number", "Nº Póliza", lambda r: r.policy_number),
        ("first_name", "Nombre", lambda r: r.first_name),
        ("last_name_1", "1er Apellido", lambda r: r.last_name_1),
        ("last_name_2", "2do Apellido", lambda r: r.last_name_2),
        ("dni", "DNI", lambda r: r.dni),
        ("birth_date", "Fecha Nacimiento", lambda r: r.birth_date),
        ("club", "Club", lambda r: r.club),
        ("insurance_type", "Tipo Seguro", lambda r: r.insurance_type),
        ("insurance_company", "Compañía", lambda r: r.insurance_company),
        ("coverage_amount", "Cobertura", lambda r: r.coverage_amount),
        ("status", "Estado", lambda r: r.status),
        ("issue_date", "Fecha Emisión", lambda r: r.issue_date),
        ("start_date", "Fecha Inicio", lambda r: r.start_date),
        ("end_date", "Fecha Fin", lambda r: r.end_date),
    ]

    output = _build_excel("Seguros", registry, rows, columns)
    filename = f"seguros_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.post("/licenses/import", response_model=ImportMembersResponse)
async def import_licenses(
    request: ImportLicensesRequest,
    create_license_use_case=Depends(get_create_license_use_case),
    update_license_use_case=Depends(get_update_license_use_case),
    license_repo=Depends(get_license_repository),
    member_repo=Depends(get_member_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Import licenses from Excel data. Super admin only."""
    if not ctx.is_super_admin:
        raise HTTPException(
            status_code=403,
            detail="Solo los super administradores pueden importar licencias"
        )

    imported = 0
    updated = 0
    failed = 0
    errors = []
    is_upsert = request.mode == "upsert"

    for idx, row in enumerate(request.licenses):
        try:
            license_number = row.get('license_number') or row.get('Nº Licencia') or row.get('nº licencia') or ''
            dni = row.get('dni') or row.get('DNI') or row.get('Dni') or ''
            grade = row.get('grade') or row.get('Grado') or row.get('Grado Técnico') or row.get('grado') or ''
            technical_grade = row.get('technical_grade') or row.get('Grado Técnico') or row.get('grado_tecnico') or 'kyu'
            instructor_category = row.get('instructor_category') or row.get('Cat. Instructor') or row.get('cat_instructor') or 'none'
            age_category = row.get('age_category') or row.get('Cat. Edad') or row.get('cat_edad') or 'adulto'
            issue_date_str = row.get('issue_date') or row.get('Fecha Emisión') or row.get('fecha_emision') or None
            expiration_date_str = row.get('expiration_date') or row.get('Fecha Expiración') or row.get('fecha_expiracion') or None
            is_renewed_raw = row.get('is_renewed') or row.get('Renovada') or row.get('renovada') or None

            if not license_number:
                errors.append(f"Fila {idx + 1}: Nº de licencia es obligatorio")
                failed += 1
                continue

            # In upsert mode, find existing license by license_number and update
            if is_upsert:
                existing = await license_repo.find_by_license_number(license_number)
                if existing:
                    update_fields = {}
                    issue_date = _parse_date(issue_date_str)
                    expiration_date = _parse_date(expiration_date_str)

                    if grade:
                        update_fields['grade'] = grade
                    if technical_grade:
                        try:
                            update_fields['technical_grade'] = TechnicalGrade(technical_grade.lower())
                        except ValueError:
                            pass
                    if instructor_category:
                        try:
                            update_fields['instructor_category'] = InstructorCategory(instructor_category.lower())
                        except ValueError:
                            pass
                    if age_category:
                        try:
                            update_fields['age_category'] = AgeCategory(age_category.lower())
                        except ValueError:
                            pass
                    if issue_date:
                        update_fields['issue_date'] = issue_date
                    if expiration_date:
                        update_fields['expiration_date'] = expiration_date
                    if is_renewed_raw is not None:
                        update_fields['is_renewed'] = str(is_renewed_raw).lower() in ('sí', 'si', 'yes', 'true', '1')

                    if update_fields:
                        await update_license_use_case.execute(
                            license_id=existing.id,
                            **update_fields
                        )
                    updated += 1
                    continue

            # For create mode, grade and DNI are required
            if not grade:
                errors.append(f"Fila {idx + 1}: Grado es obligatorio")
                failed += 1
                continue

            if not dni:
                errors.append(f"Fila {idx + 1}: DNI es obligatorio para buscar el miembro")
                failed += 1
                continue

            # Lookup member by DNI
            member = await member_repo.find_by_dni(dni)
            if not member:
                errors.append(f"Fila {idx + 1}: No se encontró miembro con DNI {dni}")
                failed += 1
                continue

            issue_date = _parse_date(issue_date_str)
            expiration_date = _parse_date(expiration_date_str)

            # Validate enums
            try:
                TechnicalGrade(technical_grade.lower())
            except ValueError:
                errors.append(f"Fila {idx + 1}: Grado técnico inválido '{technical_grade}'. Use: dan, kyu")
                failed += 1
                continue

            try:
                InstructorCategory(instructor_category.lower())
            except ValueError:
                errors.append(f"Fila {idx + 1}: Categoría instructor inválida '{instructor_category}'. Use: none, fukushidoin, shidoin")
                failed += 1
                continue

            try:
                AgeCategory(age_category.lower())
            except ValueError:
                errors.append(f"Fila {idx + 1}: Categoría edad inválida '{age_category}'. Use: infantil, adulto")
                failed += 1
                continue

            await create_license_use_case.execute(
                license_number=license_number,
                member_id=member.id,
                grade=grade,
                issue_date=issue_date,
                expiration_date=expiration_date,
                technical_grade=technical_grade.lower(),
                instructor_category=instructor_category.lower(),
                age_category=age_category.lower(),
            )
            imported += 1

        except Exception as e:
            failed += 1
            errors.append(f"Fila {idx + 1}: {str(e)}")

    return ImportMembersResponse(
        success=failed == 0,
        imported=imported,
        updated=updated,
        failed=failed,
        errors=errors
    )


INSURANCE_TYPE_ALIASES = {
    'accidente': 'accident',
    'rc': 'civil_liability',
    'responsabilidad_civil': 'civil_liability',
}


def _insurance_type(cell) -> Optional[InsuranceType]:
    normalized = str(cell).lower().replace(' ', '_')
    try:
        return InsuranceType(INSURANCE_TYPE_ALIASES.get(normalized, normalized))
    except ValueError:
        return None


def _insurances_meant_by_row(
    sharing_policy_number: list[Insurance],
    member_id: Optional[str],
    insurance_type: Optional[InsuranceType],
    start_date: Optional[datetime],
) -> list[Insurance]:
    matches = [
        insurance for insurance in sharing_policy_number
        if (not member_id or insurance.member_id == member_id)
        and (not insurance_type or insurance.insurance_type == insurance_type)
    ]
    if len(matches) > 1 and start_date:
        return [
            insurance for insurance in matches
            if insurance.start_date and insurance.start_date.date() == start_date.date()
        ]
    return matches


@router.post("/insurances/import", response_model=ImportMembersResponse)
async def import_insurances(
    request: ImportInsurancesRequest,
    create_insurance_use_case=Depends(get_create_insurance_use_case),
    update_insurance_use_case=Depends(get_update_insurance_use_case),
    insurance_repo=Depends(get_insurance_repository),
    member_repo=Depends(get_member_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Import insurances from Excel data. Super admin only."""
    if not ctx.is_super_admin:
        raise HTTPException(
            status_code=403,
            detail="Solo los super administradores pueden importar seguros"
        )

    imported = 0
    updated = 0
    failed = 0
    errors = []
    is_upsert = request.mode == "upsert"

    for idx, row in enumerate(request.insurances):
        try:
            policy_number = row.get('policy_number') or row.get('Nº Póliza') or row.get('nº poliza') or ''
            dni = row.get('dni') or row.get('DNI') or row.get('Dni') or ''
            ins_type = row.get('insurance_type') or row.get('Tipo Seguro') or row.get('tipo_seguro') or 'accident'
            company = row.get('insurance_company') or row.get('Compañía') or row.get('compania') or ''
            coverage_str = row.get('coverage_amount') or row.get('Cobertura') or row.get('cobertura') or None
            start_date_str = row.get('start_date') or row.get('Fecha Inicio') or row.get('fecha_inicio') or None
            end_date_str = row.get('end_date') or row.get('Fecha Fin') or row.get('fecha_fin') or None

            if not policy_number:
                errors.append(f"Fila {idx + 1}: Nº de póliza es obligatorio")
                failed += 1
                continue

            member = await member_repo.find_by_dni(dni) if dni else None
            insurance_type = _insurance_type(ins_type)

            if is_upsert and (member or not dni):
                matches = _insurances_meant_by_row(
                    await insurance_repo.find_all_by_policy_number(policy_number),
                    member.id if member else None,
                    insurance_type,
                    _parse_date(start_date_str),
                )
                if len(matches) > 1:
                    errors.append(f"Fila {idx + 1}: Varios seguros coinciden con esta fila; indica la fecha de inicio")
                    failed += 1
                    continue
                if matches:
                    existing = matches[0]
                    update_fields = {}
                    start_date = _parse_date(start_date_str)
                    end_date = _parse_date(end_date_str)

                    if company:
                        update_fields['insurance_company'] = company
                    if start_date:
                        update_fields['start_date'] = start_date
                    if end_date:
                        update_fields['end_date'] = end_date
                    if coverage_str:
                        try:
                            update_fields['coverage_amount'] = _money(coverage_str)
                        except (ValueError, TypeError):
                            pass

                    if update_fields:
                        await update_insurance_use_case.execute(
                            insurance_id=existing.id,
                            **update_fields
                        )
                    updated += 1
                    continue

            # For create mode, company and DNI are required
            if not company:
                errors.append(f"Fila {idx + 1}: Compañía es obligatoria")
                failed += 1
                continue

            if not dni:
                errors.append(f"Fila {idx + 1}: DNI es obligatorio para buscar el miembro")
                failed += 1
                continue

            if not member:
                errors.append(f"Fila {idx + 1}: No se encontró miembro con DNI {dni}")
                failed += 1
                continue

            start_date = _parse_date(start_date_str)
            end_date = _parse_date(end_date_str)

            if not start_date or not end_date:
                errors.append(f"Fila {idx + 1}: Fechas de inicio y fin son obligatorias")
                failed += 1
                continue

            if not insurance_type:
                errors.append(f"Fila {idx + 1}: Tipo de seguro inválido '{ins_type}'. Use: accident, civil_liability")
                failed += 1
                continue

            coverage_amount = None
            if coverage_str:
                try:
                    coverage_amount = _money(coverage_str)
                except (ValueError, TypeError):
                    pass

            await create_insurance_use_case.execute(
                member_id=member.id,
                policy_number=policy_number,
                insurance_company=company,
                start_date=start_date,
                end_date=end_date,
                insurance_type=insurance_type.value,
                coverage_amount=coverage_amount
            )
            imported += 1

        except Exception as e:
            failed += 1
            errors.append(f"Fila {idx + 1}: {str(e)}")

    return ImportMembersResponse(
        success=failed == 0,
        imported=imported,
        updated=updated,
        failed=failed,
        errors=errors
    )


PAYMENT_TYPE_FROM_LABEL = {v.lower(): k for k, v in PAYMENT_TYPE_LABELS.items()}
PAYMENT_TYPE_FROM_LABEL.update({k: k for k in PAYMENT_TYPE_LABELS})


@router.get("/payments/export")
async def export_payments(
    payment_year: int = Query(..., description="Year to export payments for"),
    columns: Optional[str] = Query(None, description="Comma-separated column keys to include"),
    member_payment_repo=Depends(get_member_payment_repository),
    payment_repo=Depends(get_payment_repository),
    member_repo=Depends(get_member_repository),
    club_repo=Depends(get_club_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Export payments to Excel. Super admin only."""
    if not ctx.is_super_admin:
        raise HTTPException(
            status_code=403,
            detail="Solo los super administradores pueden exportar pagos"
        )

    clubs = await club_repo.find_all()

    lines = []
    for club in clubs:
        if not club.id or not club.is_active:
            continue

        members = await member_repo.find_by_club_id(club.id)
        member_map = {m.id: m for m in members if m.id}
        member_ids = list(member_map.keys())

        if not member_ids:
            continue

        payments = await member_payment_repo.find_by_member_ids_year(
            member_ids=member_ids,
            payment_year=payment_year
        )
        lines.extend((payment, member_map.get(payment.member_id), club) for payment in payments)

    line_payments = await line_payments_for([payment for payment, _, _ in lines], payment_repo)

    def _make_payment_row(payment, member, club, paid):
        dni = (member.dni or '') if member else ''
        return type('Row', (), {
            'club': club.name,
            'first_name': member.first_name if member else '',
            'last_name_1': _split_last_name(member.last_name if member else '')[0],
            'last_name_2': _split_last_name(member.last_name if member else '')[1],
            'dni': '' if dni == 'null' else dni,
            'payment_type': PAYMENT_TYPE_LABELS.get(payment.payment_type.value, payment.payment_type.value),
            'concept': payment.concept,
            'amount': payment.amount,
            'status': payment.status.value,
            'paid_at': paid.payment_date if paid else None,
            'payment_year': payment.payment_year,
        })()

    rows = [_make_payment_row(*line, line_payment.paid) for line, line_payment in zip(lines, line_payments)]
    newest_first = sorted(rows, key=lambda r: r.paid_at or datetime.min, reverse=True)

    registry = [
        ("club", "Club", lambda r: r.club),
        ("first_name", "Nombre", lambda r: r.first_name),
        ("last_name_1", "1er Apellido", lambda r: r.last_name_1),
        ("last_name_2", "2do Apellido", lambda r: r.last_name_2),
        ("dni", "DNI", lambda r: r.dni),
        ("payment_type", "Tipo Pago", lambda r: r.payment_type),
        ("concept", "Concepto", lambda r: r.concept),
        ("amount", "Monto", lambda r: r.amount),
        ("status", "Estado", lambda r: r.status),
        ("paid_at", "Fecha Pago", lambda r: _madrid_date(r.paid_at)),
        ("payment_year", "Año", lambda r: r.payment_year),
    ]

    output = _build_excel("Pagos", registry, newest_first, columns)
    filename = f"pagos_export_{payment_year}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.post("/payments/import", response_model=ImportMembersResponse)
async def import_payments(
    request: ImportPaymentsRequest,
    member_payment_repo=Depends(get_member_payment_repository),
    member_repo=Depends(get_member_repository),
    ctx: AuthContext = Depends(get_auth_context)
):
    """Import member payments from Excel data. Super admin only."""
    if not ctx.is_super_admin:
        raise HTTPException(
            status_code=403,
            detail="Solo los super administradores pueden importar pagos"
        )

    imported = 0
    updated = 0
    failed = 0
    errors = []
    is_upsert = request.mode == "upsert"

    for idx, row in enumerate(request.payments):
        try:
            dni = row.get('dni') or row.get('DNI') or row.get('Dni') or ''
            # Treat the string "null" as empty (bad data in DB)
            if isinstance(dni, str) and dni.strip().lower() == 'null':
                dni = ''
            tipo_pago = row.get('tipo_pago') or row.get('Tipo Pago') or row.get('payment_type') or ''
            year_raw = row.get('ano') or row.get('Año') or row.get('Ano') or row.get('payment_year') or ''
            monto_raw = row.get('monto') or row.get('Monto') or row.get('amount') or 0
            estado = row.get('estado') or row.get('Estado') or row.get('status') or 'completed'
            concepto = _cell_text(row.get('concepto') or row.get('Concepto') or row.get('concept'))

            if not dni:
                if is_upsert:
                    # In upsert mode, skip rows without DNI (can't match member)
                    continue
                errors.append(f"Fila {idx + 1}: DNI es obligatorio")
                failed += 1
                continue

            if len(concepto) > MAX_CONCEPT_LENGTH:
                errors.append(f"Fila {idx + 1}: Concepto demasiado largo")
                failed += 1
                continue

            if not tipo_pago:
                errors.append(f"Fila {idx + 1}: Tipo de pago es obligatorio")
                failed += 1
                continue

            try:
                payment_year = int(year_raw)
            except (ValueError, TypeError):
                errors.append(f"Fila {idx + 1}: Año inválido '{year_raw}'")
                failed += 1
                continue

            try:
                amount = _money(monto_raw)
            except (ValueError, TypeError):
                errors.append(f"Fila {idx + 1}: Monto inválido '{monto_raw}'")
                failed += 1
                continue

            tipo_normalized = tipo_pago.lower().strip()
            payment_type_value = PAYMENT_TYPE_FROM_LABEL.get(tipo_normalized, tipo_normalized)
            try:
                payment_type = MemberPaymentType(payment_type_value)
            except ValueError:
                valid = ', '.join(PAYMENT_TYPE_LABELS.values())
                errors.append(f"Fila {idx + 1}: Tipo de pago inválido '{tipo_pago}'. Use: {valid}")
                failed += 1
                continue

            estado_normalized = estado.lower().strip()
            try:
                payment_status = MemberPaymentStatus(estado_normalized)
            except ValueError:
                errors.append(f"Fila {idx + 1}: Estado inválido '{estado}'. Use: pending, completed, refunded")
                failed += 1
                continue

            member = await member_repo.find_by_dni(dni)
            if not member:
                errors.append(f"Fila {idx + 1}: No se encontró miembro con DNI {dni}")
                failed += 1
                continue

            if is_upsert:
                existing_payments = await member_payment_repo.find_by_member_year(
                    member_id=member.id,
                    payment_year=payment_year
                )
                existing = None
                for ep in existing_payments:
                    if ep.payment_type == payment_type:
                        existing = ep
                        break

                if existing:
                    existing.amount = amount
                    existing.status = payment_status
                    if concepto:
                        existing.concept = concepto
                    existing.updated_at = datetime.utcnow()
                    await member_payment_repo.update(existing)
                    updated += 1
                    continue

            if not concepto:
                concepto = f"{PAYMENT_TYPE_LABELS.get(payment_type.value, payment_type.value)} {payment_year}"

            new_payment = MemberPayment(
                payment_id=f"import_{datetime.now().strftime('%Y%m%d%H%M%S')}_{idx}",
                member_id=member.id,
                payment_year=payment_year,
                payment_type=payment_type,
                concept=concepto,
                amount=amount,
                status=payment_status
            )
            await member_payment_repo.create(new_payment)
            imported += 1

        except Exception as e:
            failed += 1
            errors.append(f"Fila {idx + 1}: {str(e)}")

    return ImportMembersResponse(
        success=failed == 0,
        imported=imported,
        updated=updated,
        failed=failed,
        errors=errors
    )
