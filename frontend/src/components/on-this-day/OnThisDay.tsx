import { es } from "react-day-picker/locale";
import {
  AlertCircle,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileDown,
  Printer,
} from "lucide-react";
import { useRef, useState } from "react";

import { Alert, AlertAction, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { paperUrl, type Edition, type Paper } from "@/lib/api/on-this-day";
import { formatLongDate, parseIsoDate, shiftIsoDate, toIsoDate, todayInMadrid } from "@/lib/dates";

import PaperPreview from "./PaperPreview";
import { useEdition } from "./use-edition";
import { useQueryState } from "./use-query-state";

const parseDate = (raw: string | null) => (parseIsoDate(raw) ? (raw as string) : todayInMadrid());
const parsePaper = (raw: string | null): Paper => (raw === "white" ? "white" : "sepia");

export default function OnThisDay() {
  const [date, setDate] = useQueryState("date", parseDate);
  const [paper, setPaper] = useQueryState<Paper>("paper", parsePaper);
  const { state, reload } = useEdition(date);
  const frameRef = useRef<HTMLIFrameElement>(null);
  const src = paperUrl(date, paper);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <DateControls date={date} onChange={setDate} />
        <ToggleGroup
          type="single"
          variant="outline"
          value={paper}
          onValueChange={(value) => value && setPaper(value as Paper)}
          aria-label="Papel"
          className="ml-auto"
        >
          <ToggleGroupItem value="sepia">Papel sepia</ToggleGroupItem>
          <ToggleGroupItem value="white" title="Sin fondo ni textura: ahorra tinta al imprimir">
            Papel blanco
          </ToggleGroupItem>
        </ToggleGroup>
      </div>

      <section aria-live="polite" aria-busy={state.kind === "loading"}>
        {state.kind === "loading" && <Skeleton className="h-5 w-72 max-w-full" />}
        {state.kind === "success" && <Summary edition={state.edition} />}
        {state.kind === "error" && (
          <Alert variant="destructive">
            <AlertCircle aria-hidden="true" />
            <AlertTitle>No hay portada</AlertTitle>
            <AlertDescription>{state.message}</AlertDescription>
            <AlertAction>
              <Button size="sm" variant="outline" onClick={reload}>
                Reintentar
              </Button>
            </AlertAction>
          </Alert>
        )}
      </section>

      {state.kind !== "error" && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild variant="outline" size="sm">
              <a href={src} target="_blank" rel="noreferrer">
                <ExternalLink aria-hidden="true" />
                Abrir HTML
              </a>
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => frameRef.current?.contentWindow?.print()}
            >
              <Printer aria-hidden="true" />
              Imprimir / guardar PDF
            </Button>
            <Button variant="outline" size="sm" disabled aria-describedby="pdf-hint">
              <FileDown aria-hidden="true" />
              Generar PDF
            </Button>
            <span id="pdf-hint" className="text-xs text-muted-foreground">
              Llegará con Gotenberg. De momento, imprime en A3 (o A4 al 71 %) sin márgenes y con
              gráficos de fondo.
            </span>
          </div>

          <PaperPreview
            src={src}
            title={`Portada de MSF Times del ${formatLongDate(date)}`}
            pages={state.kind === "success" ? state.edition.pages : 1}
            frameRef={frameRef}
          />
        </>
      )}

      {state.kind === "success" && state.edition.stories.length > 0 && (
        <StoryList edition={state.edition} />
      )}
    </div>
  );
}

function DateControls({ date, onChange }: { date: string; onChange: (date: string) => void }) {
  const [open, setOpen] = useState(false);
  const today = todayInMadrid();

  return (
    <div className="flex items-center gap-1">
      <Button
        variant="outline"
        size="icon"
        aria-label="Día anterior"
        onClick={() => onChange(shiftIsoDate(date, -1))}
      >
        <ChevronLeft aria-hidden="true" />
      </Button>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button variant="outline" className="min-w-52 justify-start font-normal">
            <CalendarDays aria-hidden="true" />
            <span className="sr-only">Fecha de la edición: </span>
            {formatLongDate(date)}
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-auto p-0" align="start">
          <Calendar
            mode="single"
            locale={es}
            captionLayout="dropdown"
            selected={parseIsoDate(date) ?? undefined}
            defaultMonth={parseIsoDate(date) ?? undefined}
            onSelect={(selected) => {
              if (!selected) return;
              onChange(toIsoDate(selected));
              setOpen(false);
            }}
          />
        </PopoverContent>
      </Popover>
      <Button
        variant="outline"
        size="icon"
        aria-label="Día siguiente"
        onClick={() => onChange(shiftIsoDate(date, 1))}
      >
        <ChevronRight aria-hidden="true" />
      </Button>
      <Button variant="ghost" disabled={date === today} onClick={() => onChange(today)}>
        Hoy
      </Button>
    </div>
  );
}

function Summary({ edition }: { edition: Edition }) {
  const { total, years, pages } = edition;
  if (total === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        msf.es no publicó ninguna noticia un día como este. La portada lo cuenta igualmente.
      </p>
    );
  }
  const first = years[0]?.year;
  const last = years[years.length - 1]?.year;
  return (
    <p className="text-sm text-muted-foreground">
      <strong className="font-medium text-foreground">
        {total} {total === 1 ? "noticia" : "noticias"}
      </strong>{" "}
      {first === last
        ? `de ${first}`
        : `de ${years.length} años distintos, entre ${first} y ${last}`}
      {pages > 1 && ` · ${pages} páginas`}
    </p>
  );
}

function StoryList({ edition }: { edition: Edition }) {
  return (
    <details className="rounded-lg border px-4 py-3 text-sm">
      <summary className="cursor-pointer font-medium">Noticias de esta edición</summary>
      <ol className="mt-3 flex flex-col gap-2">
        {edition.stories.map((story) => (
          <li key={story.slug} className="flex gap-3">
            <span className="w-10 shrink-0 text-muted-foreground tabular-nums">{story.year}</span>
            <span>
              <a
                href={story.url}
                target="_blank"
                rel="noreferrer"
                className="underline-offset-4 hover:underline"
              >
                {story.title}
              </a>
              {story.place && <span className="text-muted-foreground"> · {story.place}</span>}
            </span>
          </li>
        ))}
      </ol>
    </details>
  );
}
