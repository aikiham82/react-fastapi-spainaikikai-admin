import { formatGradeEs } from '@/core/utils/grade';
import type { Member } from '@/features/members/data/schemas/member.schema';
import type {
  AnnualPaymentItemType,
  AnnualPaymentPrices,
  MemberPaymentAssignment,
} from '../data/schemas/annual-payment.schema';

export type LicenceItem = 'kyu' | 'kyu_infantil' | 'dan' | 'fukushidoin' | 'shidoin';
type InsuranceItem = 'seguro_accidentes' | 'seguro_rc';
export type MemberItem = LicenceItem | InsuranceItem;

const LICENCE_ITEMS: readonly LicenceItem[] = ['kyu', 'kyu_infantil', 'dan', 'fukushidoin', 'shidoin'];
const INSTRUCTOR_ITEMS: readonly LicenceItem[] = ['fukushidoin', 'shidoin'];
const GRADE_ITEMS: readonly LicenceItem[] = ['kyu', 'kyu_infantil', 'dan'];
const MEMBER_ITEMS: readonly MemberItem[] = [...LICENCE_ITEMS, 'seguro_accidentes', 'seguro_rc'];
const CHILD_MAX_AGE = 14;

export const PRICE_CONCEPT_LABELS: Record<AnnualPaymentItemType, string> = {
  club_fee: 'Cuota anual del club',
  kyu: 'Licencia Kyu',
  kyu_infantil: 'Licencia Kyu infantil',
  dan: 'Licencia Dan',
  fukushidoin: 'Licencia Fukushidoin',
  shidoin: 'Licencia Shidoin',
  seguro_accidentes: 'Seguro de accidentes',
  seguro_rc: 'Seguro de responsabilidad civil',
};

export const LICENCE_LABELS: Record<LicenceItem, string> = {
  kyu: PRICE_CONCEPT_LABELS.kyu,
  kyu_infantil: PRICE_CONCEPT_LABELS.kyu_infantil,
  dan: PRICE_CONCEPT_LABELS.dan,
  fukushidoin: PRICE_CONCEPT_LABELS.fukushidoin,
  shidoin: PRICE_CONCEPT_LABELS.shidoin,
};

export const INSURANCE_LABELS: Record<InsuranceItem, string> = {
  seguro_accidentes: PRICE_CONCEPT_LABELS.seguro_accidentes,
  seguro_rc: 'Seguro RC',
};

export interface ChecklistRow {
  memberId: string;
  memberName: string;
  grade: string;
  licence: LicenceItem;
  licenceChoices: readonly LicenceItem[];
  licencePaid: boolean;
  accidentPaid: boolean;
  rcPaid: boolean;
  isUpToDate: boolean;
}

export const isInstructor = (item: LicenceItem): boolean => INSTRUCTOR_ITEMS.includes(item);

const ageOn = (birthDate: string | undefined, today: Date): number | null => {
  if (!birthDate) return null;
  const born = new Date(birthDate);
  if (Number.isNaN(born.getTime())) return null;
  let age = today.getFullYear() - born.getFullYear();
  const beforeBirthday =
    today.getMonth() < born.getMonth() ||
    (today.getMonth() === born.getMonth() && today.getDate() < born.getDate());
  if (beforeBirthday) age -= 1;
  return age;
};

const gradeItemOf = (member: Member, today: Date): LicenceItem => {
  const summary = member.license_summary;
  if (summary?.technical_grade === 'dan') return 'dan';
  const age = ageOn(member.birth_date, today);
  if (age !== null) return age <= CHILD_MAX_AGE ? 'kyu_infantil' : 'kyu';
  return summary?.grade?.toLowerCase().includes('infantil') ? 'kyu_infantil' : 'kyu';
};

const licenceItemOf = (member: Member, today: Date): LicenceItem => {
  const instructor = member.license_summary?.instructor_category;
  return instructor === 'fukushidoin' || instructor === 'shidoin' ? instructor : gradeItemOf(member, today);
};

const licenceChoicesOf = (member: Member, licence: LicenceItem, today: Date): readonly LicenceItem[] => {
  if (!member.license_summary) return member.dni?.trim() ? LICENCE_ITEMS : GRADE_ITEMS;
  if (isInstructor(licence)) return [licence, gradeItemOf(member, today)];
  if (licence === 'kyu' || licence === 'kyu_infantil') return [licence, 'dan'];
  return [];
};

const paidTypesByMember = (paid: MemberPaymentAssignment[]): Map<string, Set<string>> =>
  new Map(paid.map((a) => [a.member_id, new Set(a.payment_types)]));

const fullName = (member: Member) => `${member.first_name} ${member.last_name}`.trim();

const byName = (a: ChecklistRow, b: ChecklistRow) => a.memberName.localeCompare(b.memberName, 'es');

export const buildChecklistRows = (
  members: Member[],
  paidAssignments: MemberPaymentAssignment[] = [],
  today: Date = new Date(),
): ChecklistRow[] => {
  const paid = paidTypesByMember(paidAssignments);
  const rows = members.map((member): ChecklistRow => {
    const held = licenceItemOf(member, today);
    const paidTypes = paid.get(member.id) ?? new Set<string>();
    const paidLicence =
      INSTRUCTOR_ITEMS.find((item) => paidTypes.has(item)) ?? LICENCE_ITEMS.find((item) => paidTypes.has(item));
    const licencePaid = paidLicence !== undefined;
    const licence = paidLicence ?? held;
    const accidentPaid = paidTypes.has('seguro_accidentes');
    const rcPaid = paidTypes.has('seguro_rc');
    return {
      memberId: member.id,
      memberName: fullName(member),
      grade: member.license_summary?.grade ? formatGradeEs(member.license_summary.grade) : 'Sin licencia',
      licence,
      licenceChoices: licenceChoicesOf(member, held, today),
      licencePaid,
      accidentPaid,
      rcPaid,
      isUpToDate: licencePaid && accidentPaid && (rcPaid || isInstructor(licence)),
    };
  });
  return [
    ...rows.filter((row) => !row.isUpToDate).sort(byName),
    ...rows.filter((row) => row.isUpToDate).sort(byName),
  ];
};

export const pendingInsuranceOf = (row: ChecklistRow, licence: LicenceItem = row.licence): InsuranceItem[] => [
  ...(row.accidentPaid ? [] : (['seguro_accidentes'] as const)),
  ...(!row.rcPaid && !isInstructor(licence) ? (['seguro_rc'] as const) : []),
];

const pendingItemsOf = (row: ChecklistRow, licence: LicenceItem = row.licence): MemberItem[] => [
  ...(row.licencePaid ? [] : [licence]),
  ...pendingInsuranceOf(row, licence),
];

export const tickedLicenceOf = (ticked: Set<string>, row: ChecklistRow): LicenceItem =>
  row.licenceChoices.find((item) => ticked.has(item)) ?? row.licence;

export const sanitizeAssignments = (
  assignments: MemberPaymentAssignment[],
  rows: ChecklistRow[],
): MemberPaymentAssignment[] => {
  const byMember = new Map(rows.map((row) => [row.memberId, row]));
  return assignments.flatMap((assignment) => {
    const row = byMember.get(assignment.member_id);
    if (!row) return [];
    const ticked = new Set(assignment.payment_types);
    const licence = tickedLicenceOf(ticked, row);
    const types: MemberItem[] = [
      ...(!row.licencePaid && ticked.has(licence) ? [licence] : []),
      ...pendingInsuranceOf(row, licence).filter((item) => ticked.has(item)),
    ];
    return types.length > 0 ? [{ ...assignment, payment_types: types }] : [];
  });
};

export const tickedItemsOf = (assignments: MemberPaymentAssignment[], memberId: string): Set<string> =>
  new Set(assignments.find((a) => a.member_id === memberId)?.payment_types ?? []);

export const toggleItems = (
  assignments: MemberPaymentAssignment[],
  row: ChecklistRow,
  items: MemberItem[],
): MemberPaymentAssignment[] => {
  const next = tickedItemsOf(assignments, row.memberId);
  const allTicked = items.every((item) => next.has(item));
  items.forEach((item) => (allTicked ? next.delete(item) : next.add(item)));
  const others = assignments.filter((a) => a.member_id !== row.memberId);
  if (next.size === 0) return others;
  return [...others, { member_id: row.memberId, member_name: row.memberName, payment_types: [...next] }];
};

export const chooseLicence = (
  assignments: MemberPaymentAssignment[],
  row: ChecklistRow,
  licence: LicenceItem,
): MemberPaymentAssignment[] => {
  const ticked = tickedItemsOf(assignments, row.memberId);
  const insurance = pendingInsuranceOf(row, licence).filter((item) => ticked.has(item));
  const others = assignments.filter((a) => a.member_id !== row.memberId);
  return [...others, { member_id: row.memberId, member_name: row.memberName, payment_types: [licence, ...insurance] }];
};

export const tickAllPending = (
  rows: ChecklistRow[],
  assignments: MemberPaymentAssignment[] = [],
): MemberPaymentAssignment[] =>
  rows.flatMap((row) => {
    const licence = tickedLicenceOf(tickedItemsOf(assignments, row.memberId), row);
    const items = pendingItemsOf(row, licence);
    return items.length > 0
      ? [{ member_id: row.memberId, member_name: row.memberName, payment_types: items }]
      : [];
  });

export type RenewKind = 'licencia' | 'accidentes' | 'rc';

const RENEWED_ITEMS: Record<RenewKind, (item: MemberItem) => boolean> = {
  licencia: (item) => LICENCE_ITEMS.includes(item as LicenceItem),
  accidentes: (item) => item === 'seguro_accidentes',
  rc: (item) => item === 'seguro_rc' || INSTRUCTOR_ITEMS.includes(item as LicenceItem),
};

export const renewalAssignments = (
  rows: ChecklistRow[],
  memberId: string,
  kind: RenewKind,
): MemberPaymentAssignment[] =>
  tickAllPending(rows.filter((row) => row.memberId === memberId))
    .map((assignment) => ({
      ...assignment,
      payment_types: assignment.payment_types.filter((item) => RENEWED_ITEMS[kind](item as MemberItem)),
    }))
    .filter((assignment) => assignment.payment_types.length > 0);

type ItemCounts = Record<MemberItem, number>;

export const deriveCounts = (assignments: MemberPaymentAssignment[]): ItemCounts => {
  const counts = Object.fromEntries(MEMBER_ITEMS.map((item) => [item, 0])) as ItemCounts;
  assignments.forEach((assignment) => {
    assignment.payment_types.forEach((type) => {
      if (type in counts) counts[type as MemberItem] += 1;
    });
  });
  return counts;
};

export const requiredPriceConcepts = (rows: ChecklistRow[], clubFeePaid: boolean): AnnualPaymentItemType[] => {
  const needed = new Set<AnnualPaymentItemType>();
  if (!clubFeePaid) needed.add('club_fee');
  rows.forEach((row) => pendingItemsOf(row).forEach((item) => needed.add(item)));
  return [...needed];
};

export const missingPriceConcepts = (
  prices: Partial<AnnualPaymentPrices> | null | undefined,
  required: AnnualPaymentItemType[],
): AnnualPaymentItemType[] => required.filter((concept) => prices?.[concept] == null);

export const tickedPriceConcepts = (
  assignments: MemberPaymentAssignment[],
  includeClubFee: boolean,
): AnnualPaymentItemType[] => {
  const counts = deriveCounts(assignments);
  return [
    ...(includeClubFee ? (['club_fee'] as const) : []),
    ...MEMBER_ITEMS.filter((item) => counts[item] > 0),
  ];
};
