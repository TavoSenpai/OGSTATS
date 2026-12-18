import { useEffect, useRef, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { ResponsiveSheet } from "@/components/shared/ResponsiveSheet";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/hooks/useAuth";

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (cfg: {
            client_id: string;
            callback: (resp: { credential?: string }) => void;
            auto_select?: boolean;
          }) => void;
          renderButton: (
            el: HTMLElement,
            options: Record<string, unknown>
          ) => void;
        };
      };
    };
  }
}

const GIS_SCRIPT_ID = "google-identity-services";
const GOOGLE_CLIENT_ID = (import.meta.env.VITE_GOOGLE_CLIENT_ID ?? "").trim();

function loadGisScript(): Promise<void> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Entorno sin navegador"));
  }
  if (window.google?.accounts?.id) {
    return Promise.resolve();
  }
  const existing = document.getElementById(
    GIS_SCRIPT_ID
  ) as HTMLScriptElement | null;
  if (existing) {
    return new Promise((resolve, reject) => {
      existing.addEventListener("load", () => resolve(), { once: true });
      existing.addEventListener(
        "error",
        () => reject(new Error("No se pudo cargar Google Sign-In")),
        { once: true }
      );
    });
  }
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.id = GIS_SCRIPT_ID;
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = () => resolve();
    script.onerror = () =>
      reject(new Error("No se pudo cargar Google Sign-In"));
    document.head.appendChild(script);
  });
}

export function AuthModal() {
  const {
    authModalOpen,
    authModalReason,
    closeAuthModal,
    loginWithCredential,
  } = useAuth();
  const { toast } = useToast();
  const buttonContainerRef = useRef<HTMLDivElement | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!authModalOpen) {
      setErrorMsg(null);
      setBusy(false);
      return;
    }
    if (!GOOGLE_CLIENT_ID) {
      return;
    }

    let cancelled = false;
    loadGisScript()
      .then(() => {
        if (cancelled) return;
        const gid = window.google?.accounts?.id;
        const container = buttonContainerRef.current;
        if (!gid || !container) return;

        gid.initialize({
          client_id: GOOGLE_CLIENT_ID,
          callback: async (response) => {
            if (!response.credential) {
              setErrorMsg("No se recibió credencial de Google.");
              return;
            }
            setBusy(true);
            setErrorMsg(null);
            try {
              await loginWithCredential(response.credential);
            } catch (err) {
              const msg =
                err instanceof Error
                  ? err.message
                  : "No se pudo iniciar sesión con Google.";
              setErrorMsg(msg);
              toast({
                title: "Error de autenticación",
                description: msg,
                variant: "error",
              });
            } finally {
              if (!cancelled) setBusy(false);
            }
          },
        });

        container.innerHTML = "";
        gid.renderButton(container, {
          theme: "filled_black",
          size: "large",
          text: "continue_with",
          shape: "pill",
          locale: "es",
          width: 280,
        });
      })
      .catch((err) => {
        if (!cancelled) {
          setErrorMsg(
            err instanceof Error
              ? err.message
              : "Error al inicializar Google Sign-In."
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [authModalOpen, loginWithCredential, toast]);

  return (
    <ResponsiveSheet
      open={authModalOpen}
      onOpenChange={(open) => {
        if (!open) closeAuthModal();
      }}
      title="Acceder a OGSTATS"
      description="Inicia sesión con Google para guardar tus jugadas en Mi Tracker personal."
      className="border-border bg-background text-foreground sm:max-w-md"
    >
      <div className="space-y-4 rounded-xl border border-primary/25 bg-card p-5">
        <div className="flex items-start gap-3">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-lg border border-primary/30 bg-primary/10 text-primary">
            <ShieldCheck className="size-5" />
          </div>
          <div className="space-y-1 text-xs">
            <p className="font-semibold text-foreground">
              Tracker personal sincronizado
            </p>
            <p className="leading-relaxed text-muted-foreground">
              Tus jugadas guardadas y su calificación automática quedan
              aisladas en tu cuenta privada mediante sesión segura.
            </p>
          </div>
        </div>

        {authModalReason ? (
          <p className="rounded-lg border border-signal-warning-border bg-signal-warning-soft px-3 py-2 text-xs text-signal-warning">
            {authModalReason}
          </p>
        ) : null}

        {GOOGLE_CLIENT_ID ? (
          <div className="flex flex-col items-center gap-2 py-2">
            <div
              ref={buttonContainerRef}
              className="flex min-h-[44px] items-center justify-center"
            />
            {busy ? (
              <p className="text-xs text-primary">Verificando sesión...</p>
            ) : null}
          </div>
        ) : (
          <p className="rounded-lg border border-border bg-background px-3 py-2.5 text-xs text-muted-foreground">
            Configura <code className="font-mono text-primary">VITE_GOOGLE_CLIENT_ID</code>{" "}
            en el entorno del frontend para habilitar el botón de Google.
          </p>
        )}

        {errorMsg ? (
          <p className="rounded-lg border border-signal-negative-border bg-signal-negative-soft px-3 py-2 text-xs text-signal-negative">
            {errorMsg}
          </p>
        ) : null}
      </div>
    </ResponsiveSheet>
  );
}
