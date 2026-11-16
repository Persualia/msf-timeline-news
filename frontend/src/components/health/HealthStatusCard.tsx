import { AlertCircle, RefreshCw } from "lucide-react";

import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { HealthReport, HealthStatus } from "@/lib/api/health";

import { useHealth } from "./use-health";

const STATUS_VIEW: Record<HealthStatus, { label: string; variant: "default" | "destructive" }> = {
  ok: { label: "Operativo", variant: "default" },
  down: { label: "Caído", variant: "destructive" },
};

const dateFormatter = new Intl.DateTimeFormat("es-ES", {
  dateStyle: "medium",
  timeStyle: "medium",
});

export default function HealthStatusCard() {
  const { state, reload } = useHealth();

  return (
    <section aria-live="polite" aria-busy={state.kind === "loading"} className="w-full max-w-md">
      {state.kind === "loading" && <LoadingCard />}
      {state.kind === "error" && <ErrorAlert message={state.message} onRetry={reload} />}
      {state.kind === "success" && <ReportCard report={state.report} onRefresh={reload} />}
    </section>
  );
}

function LoadingCard() {
  return (
    <Card>
      <CardHeader>
        <Skeleton className="h-5 w-32" />
        <Skeleton className="h-4 w-48" />
      </CardHeader>
      <CardContent className="space-y-2">
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-2/3" />
      </CardContent>
      <span className="sr-only">Comprobando el estado de la API…</span>
    </Card>
  );
}

function ErrorAlert({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <Alert variant="destructive">
      <AlertCircle aria-hidden="true" />
      <AlertTitle>API no disponible</AlertTitle>
      <AlertDescription>{message}</AlertDescription>
      <AlertAction>
        <Button size="sm" variant="outline" onClick={onRetry}>
          Reintentar
        </Button>
      </AlertAction>
    </Alert>
  );
}

function ReportCard({ report, onRefresh }: { report: HealthReport; onRefresh: () => void }) {
  const status = STATUS_VIEW[report.status];

  return (
    <Card>
      <CardHeader>
        <CardTitle>API</CardTitle>
        <CardDescription>
          Última comprobación:{" "}
          <time dateTime={report.checked_at}>
            {dateFormatter.format(new Date(report.checked_at))}
          </time>
        </CardDescription>
        <CardAction>
          <Badge variant={status.variant}>{status.label}</Badge>
        </CardAction>
      </CardHeader>
      <CardContent>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted-foreground">Versión</dt>
          <dd className="font-mono">{report.version}</dd>
          <dt className="text-muted-foreground">Dependencias</dt>
          <dd>
            {report.components.length === 0 ? (
              <span className="text-muted-foreground">Ninguna registrada</span>
            ) : (
              <ul>
                {report.components.map((component) => (
                  <li key={component.name}>
                    {component.name}: {STATUS_VIEW[component.status].label}
                  </li>
                ))}
              </ul>
            )}
          </dd>
        </dl>
        <Button className="mt-4" size="sm" variant="outline" onClick={onRefresh}>
          <RefreshCw aria-hidden="true" />
          Actualizar
        </Button>
      </CardContent>
    </Card>
  );
}
