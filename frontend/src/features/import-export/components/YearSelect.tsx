import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';

export const ALL_YEARS = 'all';

export interface YearField {
  label: string;
  allLabel: string;
  years: { value: number; label: string }[];
}

interface YearSelectProps extends YearField {
  id: string;
  value: string;
  onChange: (value: string) => void;
}

export function YearSelect({ id, label, allLabel, years, value, onChange }: YearSelectProps) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={onChange}>
        <SelectTrigger id={id} className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ALL_YEARS}>{allLabel}</SelectItem>
          {years.map((year) => (
            <SelectItem key={year.value} value={String(year.value)}>
              {year.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
