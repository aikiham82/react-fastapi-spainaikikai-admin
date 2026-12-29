import { useMutation, useQueryClient } from '@tanstack/react-query';
import { importExportService } from '../../data/services/import-export.service';
import type {
  ExportPaymentsFilters,
  ExportMembersFilters,
  ExportLicensesFilters,
  ExportInsurancesFilters,
} from '../../data/schemas/import-export.schema';
import { seasonLabel } from '@/core/utils/defaultPaymentYear';

// Shape the import endpoints return alongside a failure
interface ImportErrorLike {
  response?: { data?: { errors?: string[] } };
}
import { toast } from 'sonner';

const datedFileName = (...parts: (string | number | undefined)[]): string =>
  `${[...parts, new Date().toISOString().split('T')[0]].filter(Boolean).join('_')}.xlsx`;

export const useImportMembersMutation = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: importExportService.importMembers,
    onSuccess: (response) => {
      const parts = [];
      if (response.imported > 0) parts.push(`${response.imported} creados`);
      if (response.updated > 0) parts.push(`${response.updated} actualizados`);
      toast.success(`Miembros: ${parts.length > 0 ? parts.join(', ') : '0 procesados'}`);
      queryClient.invalidateQueries({ queryKey: ['members'] });
      queryClient.invalidateQueries({ queryKey: ['licenses'] });
    },
    onError: (error: ImportErrorLike) => {
      toast.error('Error al importar miembros');
      if (error.response?.data?.errors) {
        error.response.data.errors.forEach((err: string) => {
          toast.error(err);
        });
      }
    },
  });
};

export const useExportMembersMutation = () => {
  return useMutation({
    mutationFn: (filters?: ExportMembersFilters) => importExportService.exportMembers(filters),
    onSuccess: (blob: Blob, variables) => {
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = datedFileName('members_export', variables?.year);
      link.click();
      window.URL.revokeObjectURL(url);
      toast.success('Datos exportados exitosamente');
    },
    onError: () => {
      toast.error('Error al exportar los datos');
    },
  });
};

// License mutations
export const useImportLicensesMutation = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: importExportService.importLicenses,
    onSuccess: (response) => {
      const parts = [];
      if (response.imported > 0) parts.push(`${response.imported} creadas`);
      if (response.updated > 0) parts.push(`${response.updated} actualizadas`);
      toast.success(`Licencias: ${parts.length > 0 ? parts.join(', ') : '0 procesadas'}`);
      queryClient.invalidateQueries({ queryKey: ['licenses'] });
    },
    onError: (error: ImportErrorLike) => {
      toast.error('Error al importar licencias');
      if (error.response?.data?.errors) {
        error.response.data.errors.forEach((err: string) => {
          toast.error(err);
        });
      }
    },
  });
};

export const useExportLicensesMutation = () => {
  return useMutation({
    mutationFn: (filters?: ExportLicensesFilters) => importExportService.exportLicenses(filters),
    onSuccess: (blob: Blob) => {
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `licencias_export_${new Date().toISOString().split('T')[0]}.xlsx`;
      link.click();
      window.URL.revokeObjectURL(url);
      toast.success('Licencias exportadas exitosamente');
    },
    onError: () => {
      toast.error('Error al exportar licencias');
    },
  });
};

// Insurance mutations
export const useImportInsurancesMutation = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: importExportService.importInsurances,
    onSuccess: (response) => {
      const parts = [];
      if (response.imported > 0) parts.push(`${response.imported} creados`);
      if (response.updated > 0) parts.push(`${response.updated} actualizados`);
      toast.success(`Seguros: ${parts.length > 0 ? parts.join(', ') : '0 procesados'}`);
      queryClient.invalidateQueries({ queryKey: ['insurances'] });
    },
    onError: (error: ImportErrorLike) => {
      toast.error('Error al importar seguros');
      if (error.response?.data?.errors) {
        error.response.data.errors.forEach((err: string) => {
          toast.error(err);
        });
      }
    },
  });
};

export const useExportInsurancesMutation = () => {
  return useMutation({
    mutationFn: (filters?: ExportInsurancesFilters) => importExportService.exportInsurances(filters),
    onSuccess: (blob: Blob, variables) => {
      const year = variables?.year;
      const period = year && variables?.insurance_type === 'accident' ? seasonLabel(year) : year;
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = datedFileName('seguros_export', period);
      link.click();
      window.URL.revokeObjectURL(url);
      toast.success('Seguros exportados exitosamente');
    },
    onError: () => {
      toast.error('Error al exportar seguros');
    },
  });
};

// Payment mutations
export const useImportPaymentsMutation = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: importExportService.importPayments,
    onSuccess: (response) => {
      const parts = [];
      if (response.imported > 0) parts.push(`${response.imported} creados`);
      if (response.updated > 0) parts.push(`${response.updated} actualizados`);
      toast.success(`Pagos: ${parts.length > 0 ? parts.join(', ') : '0 procesados'}`);
      queryClient.invalidateQueries({ queryKey: ['club-payments'] });
    },
    onError: (error: ImportErrorLike) => {
      toast.error('Error al importar pagos');
      if (error.response?.data?.errors) {
        error.response.data.errors.forEach((err: string) => {
          toast.error(err);
        });
      }
    },
  });
};

export const useExportPaymentsMutation = () => {
  return useMutation({
    mutationFn: (filters: ExportPaymentsFilters) => importExportService.exportPayments(filters),
    onSuccess: (blob: Blob, variables) => {
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = datedFileName('pagos_export', variables.year ?? 'todos');
      link.click();
      window.URL.revokeObjectURL(url);
      toast.success('Pagos exportados exitosamente');
    },
    onError: () => {
      toast.error('Error al exportar pagos');
    },
  });
};
