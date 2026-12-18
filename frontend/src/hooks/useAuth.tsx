import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useToast } from "@/components/ui/ToastProvider";
import {
  ApiError,
  getAuthMe,
  loginWithGoogle,
  logoutSession,
} from "@/lib/apiClient";
import type { AuthUser } from "@/types/api";

interface AuthContextValue {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  authModalOpen: boolean;
  authModalReason: string | null;
  openAuthModal: (reason?: string) => void;
  closeAuthModal: () => void;
  loginWithCredential: (credential: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  handleAuthError: (err: unknown) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authModalReason, setAuthModalReason] = useState<string | null>(null);

  const authQuery = useQuery({
    queryKey: ["auth", "me"],
    queryFn: ({ signal }) => getAuthMe(signal),
    staleTime: 60_000,
    retry: false,
  });

  const openAuthModal = useCallback((reason?: string) => {
    setAuthModalReason(reason ?? null);
    setAuthModalOpen(true);
  }, []);

  const closeAuthModal = useCallback(() => {
    setAuthModalOpen(false);
    setAuthModalReason(null);
  }, []);

  const loginWithCredential = useCallback(
    async (credential: string): Promise<AuthUser> => {
      const res = await loginWithGoogle(credential);
      queryClient.setQueryData(["auth", "me"], {
        authenticated: true,
        user: res.user,
      });
      await queryClient.invalidateQueries({ queryKey: ["user-tracker"] });
      setAuthModalOpen(false);
      setAuthModalReason(null);
      toast({
        title: "Sesión iniciada",
        description: res.user.name
          ? `Bienvenido, ${res.user.name}.`
          : "Tu Tracker personal está sincronizado.",
        variant: "success",
      });
      return res.user;
    },
    [queryClient, toast]
  );

  const logout = useCallback(async () => {
    try {
      await logoutSession();
    } finally {
      queryClient.setQueryData(["auth", "me"], {
        authenticated: false,
        user: null,
      });
      queryClient.removeQueries({ queryKey: ["user-tracker"] });
      toast({
        title: "Sesión cerrada",
        description: "Puedes volver a acceder cuando lo necesites.",
        variant: "info",
      });
    }
  }, [queryClient, toast]);

  const handleAuthError = useCallback(
    (err: unknown): boolean => {
      if (err instanceof ApiError && err.status === 401) {
        queryClient.setQueryData(["auth", "me"], {
          authenticated: false,
          user: null,
        });
        queryClient.removeQueries({ queryKey: ["user-tracker"] });
        toast({
          title: "Sesión expirada",
          description: "Vuelve a iniciar sesión con Google para continuar.",
          variant: "warning",
        });
        openAuthModal("Tu sesión expiró. Inicia sesión con Google para continuar.");
        return true;
      }
      return false;
    },
    [openAuthModal, queryClient, toast]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user: authQuery.data?.authenticated ? authQuery.data.user : null,
      isAuthenticated: Boolean(authQuery.data?.authenticated && authQuery.data.user),
      isLoading: authQuery.isLoading,
      authModalOpen,
      authModalReason,
      openAuthModal,
      closeAuthModal,
      loginWithCredential,
      logout,
      handleAuthError,
    }),
    [
      authQuery.data,
      authQuery.isLoading,
      authModalOpen,
      authModalReason,
      openAuthModal,
      closeAuthModal,
      loginWithCredential,
      logout,
      handleAuthError,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth debe usarse dentro de AuthProvider");
  }
  return ctx;
}
