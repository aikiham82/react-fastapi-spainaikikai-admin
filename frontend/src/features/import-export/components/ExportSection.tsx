import { useState } from 'react';
import { Download, Loader2, SlidersHorizontal } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { IconTile } from '@/components/ui/graphic';
import { insuranceSeasonYear, seasonLabel } from '@/core/utils/defaultPaymentYear';
import { useMemberContext } from '@/features/members/hooks/useMemberContext';
import {
  useExportMembersMutation,
  useExportLicensesMutation,
  useExportInsurancesMutation,
  useExportPaymentsMutation,
} from '../hooks/mutations/useImportExportMutations';
import {
  EXPORT_FILTERS,
  KIND_CONFIG,
  type ExportFilterConfig,
  type ImportExportKind,
} from '../data/importExportConfig';
import { ColumnSelector } from './ColumnSelector';
import { ALL, FilterSelect } from './FilterSelect';
import { KindSelect } from './KindSelect';

interface ExportSectionProps {
  kinds: ImportExportKind[];
}

const omitPaging = <T extends object>(filters: T): Record<string, unknown> =>
  Object.fromEntries(Object.entries(filters).filter(([key]) => key !== 'limit' && key !== 'offset'));

interface YearField {
  label: string;
  allLabel: string;
  options: { value: string; label: string }[];
  hint?: string;
}

const lastFive = (latest: number) => Array.from({ length: 5 }, (_, i) => latest - i);

const calendarYears = (today: Date, hint: string): YearField => ({
  label: 'Año',
  allLabel: 'Todos',
  options: lastFive(today.getFullYear()).map((year) => ({ value: String(year), label: String(year) })),
  hint,
});

const seasons = (today: Date): YearField => ({
  label: 'Temporada',
  allLabel: 'Todas',
  options: lastFive(insuranceSeasonYear(today)).map((year) => ({ value: String(year), label: `Temporada ${seasonLabel(year)}` })),
});

const yearFieldFor = (kind: ImportExportKind, insuranceType: string | undefined): YearField | null => {
  const today = new Date();
  if (kind === 'payments') return calendarYears(today, 'Pagos cobrados en ese año. La columna «Año» del Excel es el año que cubre cada pago.');
  if (kind === 'members') return calendarYears(today, 'Quienes eran miembros ese año, no solo las altas nuevas.');
  if (kind === 'insurances' && insuranceType === 'accident') return seasons(today);
  if (kind === 'insurances' && insuranceType === 'civil_liability')
    return calendarYears(today, 'Por el año en que se pagó o, si no consta el pago, en que se registró.');
  return null;
};

const allColumnKeys = (kind: ImportExportKind) => KIND_CONFIG[kind].columns.map((c) => c.key);

export function ExportSection({ kinds }: ExportSectionProps) {
  const [kind, setKind] = useState<ImportExportKind>(kinds[0]);
  const exportMembers = useExportMembersMutation();
  const exportLicenses = useExportLicensesMutation();
  const exportInsurances = useExportInsurancesMutation();
  const exportPayments = useExportPaymentsMutation();
  const { filters: memberFilters } = useMemberContext();

  const [columnsByKind, setColumnsByKind] = useState<Record<ImportExportKind, string[]>>({
    members: allColumnKeys('members'),
    licenses: allColumnKeys('licenses'),
    insurances: allColumnKeys('insurances'),
    payments: allColumnKeys('payments'),
  });
  const [filtersByKind, setFiltersByKind] = useState<Record<string, Record<string, string>>>({});
  const [yearByKind, setYearByKind] = useState<Partial<Record<ImportExportKind, string>>>(() => ({
    payments: String(new Date().getFullYear()),
  }));

  const columns = columnsByKind[kind];
  const config = KIND_CONFIG[kind];
  const filterConfigs = EXPORT_FILTERS[kind] ?? [];
  const filtersInSight = filterConfigs.filter((filter) => filter.inSight);
  const optionFilters = filterConfigs.filter((filter) => !filter.inSight);
  const kindFilters = filtersByKind[kind] ?? {};

  const mutations = {
    members: exportMembers,
    licenses: exportLicenses,
    insurances: exportInsurances,
    payments: exportPayments,
  };
  const isPending = mutations[kind].isPending;

  const columnsParam = columns.length < config.columns.length ? columns.join(',') : undefined;

  const yearField = yearFieldFor(kind, kindFilters.insurance_type);
  const year = yearByKind[kind] ?? ALL;
  const yearParam = year === ALL ? undefined : Number(year);

  const download = () => {
    const cleanFilters = Object.fromEntries(Object.entries(kindFilters).filter(([, value]) => value));
    if (kind === 'members') {
      exportMembers.mutate({ ...omitPaging(memberFilters), year: yearParam, columns: columnsParam });
    } else if (kind === 'licenses') {
      exportLicenses.mutate({ ...cleanFilters, columns: columnsParam });
    } else if (kind === 'insurances') {
      exportInsurances.mutate({ ...cleanFilters, year: yearParam, columns: columnsParam });
    } else {
      exportPayments.mutate({ year: yearParam, columns: columnsParam });
    }
  };

  const setColumns = (next: string[]) => setColumnsByKind((prev) => ({ ...prev, [kind]: next }));
  const setYear = (value: string) => setYearByKind((prev) => ({ ...prev, [kind]: value }));
  const setFilter = (key: string, value: string) => {
    setFiltersByKind((prev) => ({ ...prev, [kind]: { ...prev[kind], [key]: value === ALL ? '' : value } }));
    if (key === 'insurance_type') setYear(ALL);
  };

  const renderFilter = (filter: ExportFilterConfig) => (
    <FilterSelect
      key={filter.key}
      id={`export-${kind}-${filter.key}`}
      label={filter.label}
      options={filter.options}
      value={kindFilters[filter.key] || ALL}
      onChange={(value) => setFilter(filter.key, value)}
      hint={filter.key === 'insurance_type' && !yearField ? 'Elige un tipo para filtrar por año o temporada' : undefined}
    />
  );

  const hasMemberFilters = Object.values(omitPaging(memberFilters)).some(Boolean);

  return (
    <section aria-labelledby="export-title" className="min-w-0 space-y-5 rounded-[18px] bg-card p-5 shadow-card sm:p-6">
      <div className="flex items-center gap-3">
        <IconTile icon={Download} tone="brand" />
        <div className="min-w-0">
          <h2 id="export-title" className="text-lg font-semibold text-foreground">
            Descargar Excel
          </h2>
          <p className="text-sm text-muted-foreground">Guarda los datos en tu ordenador.</p>
        </div>
      </div>

      <KindSelect id="export-kind" label="¿Qué quieres descargar?" kinds={kinds} value={kind} onChange={setKind} />

      {filtersInSight.map(renderFilter)}

      {yearField && <FilterSelect id="export-year" {...yearField} value={year} onChange={setYear} />}

      {kind === 'members' && hasMemberFilters && (
        <p className="text-sm text-muted-foreground">Se descargan solo los miembros que has filtrado en la lista.</p>
      )}

      <details className="group rounded-xl border border-border">
        <summary className="flex min-h-11 cursor-pointer items-center gap-2 px-4 text-sm font-medium text-foreground">
          <SlidersHorizontal className="size-4 text-muted-foreground" aria-hidden="true" />
          Opciones
        </summary>
        <div className="space-y-5 border-t border-border p-4">
          {optionFilters.length > 0 && <div className="grid gap-4 sm:grid-cols-2">{optionFilters.map(renderFilter)}</div>}
          <ColumnSelector columns={config.columns} selectedKeys={columns} onChange={setColumns} />
        </div>
      </details>

      <Button onClick={() => download()} disabled={isPending || columns.length === 0} className="min-h-11 w-full sm:w-auto">
        {isPending ? <Loader2 className="size-4 animate-spin" aria-hidden="true" /> : <Download className="size-4" aria-hidden="true" />}
        {isPending ? 'Descargando...' : 'Descargar Excel'}
      </Button>
    </section>
  );
}
