import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error?.message || "Ocurrió un error inesperado en la interfaz.",
    };
  }

  componentDidCatch(_error: Error, _info: ErrorInfo) {
    // Error captured and displayed via fallback UI
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 px-4 text-center">
          <div className="flex size-12 items-center justify-center rounded-xl border border-signal-negative-border bg-signal-negative-soft text-signal-negative">
            <AlertTriangle className="size-6" />
          </div>
          <div className="max-w-md space-y-1">
            <h1 className="font-heading text-base font-bold text-foreground">
              Algo salió mal al cargar esta vista
            </h1>
            <p className="text-xs text-muted-foreground">{this.state.message}</p>
          </div>
          <Button
            type="button"
            size="sm"
            onClick={() => window.location.reload()}
            className="min-h-10 gap-1.5"
          >
            <RefreshCw className="size-3.5" />
            Recargar página
          </Button>
        </div>
      );
    }
    return this.props.children;
  }
}
