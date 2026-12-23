import React, { useEffect, useRef } from "react";
import type { Evidence, PassageResponse } from "../../types/api";

export interface Place {
  start: number;
  end: number;
  text: string;
}

export const placeOf = (source: Evidence | PassageResponse): Place => ({
  start: source.start,
  end: source.end,
  text: "quote" in source ? source.quote : source.text,
});

/** A quote from the resume. Pressing it shows where it stands in the full text. */
export const Quote: React.FC<{ place: Place; section: string; onOpen: (place: Place) => void }> = ({
  place,
  section,
  onOpen,
}) => (
  <button
    type="button"
    onClick={() => onOpen(place)}
    title="Show in the resume"
    className="block w-full rounded-lg bg-subtle px-3 py-2 text-left text-sm hover:outline hover:outline-accent"
  >
    “{place.text.trim()}”<span className="ml-2 text-xs text-muted">{section}</span>
  </button>
);

/** Text with small buttons for the passages that prove it. */
export const Cited: React.FC<{
  text: string;
  citations: (string | null)[];
  passages: { id: string; section: string; text: string }[];
  onOpen: (id: string) => void;
}> = ({ text, citations, passages, onOpen }) => (
  <>
    {text}
    {citations.map((id) => {
      const passage = passages.find((p) => p.id === id);
      return (
        passage && (
          <button
            key={passage.id}
            type="button"
            onClick={() => onOpen(passage.id)}
            title={passage.text}
            aria-label={`Show the source in ${passage.section}`}
            className="ml-1.5 rounded bg-accent-soft px-1.5 text-xs font-medium text-accent hover:underline"
          >
            {passage.section}
          </button>
        )
      );
    })}
  </>
);

export const ResumeText: React.FC<{ text: string; place: Place | null }> = ({ text, place }) => {
  const mark = useRef<HTMLElement>(null);
  useEffect(() => {
    mark.current?.scrollIntoView?.({ block: "center" });
  }, [place]);

  // Blind review removes parts of the text, which moves everything after them.
  let start = -1;
  if (place) start = text.slice(place.start, place.end) === place.text ? place.start : text.indexOf(place.text);
  const end = start + (place?.text.length ?? 0);
  return (
    <div className="card max-h-[75vh] overflow-y-auto p-5 text-sm leading-relaxed break-words whitespace-pre-wrap" tabIndex={0} role="region" aria-label="Resume text">
      {start < 0 ? (
        text
      ) : (
        <>
          {text.slice(0, start)}
          <mark ref={mark}>{text.slice(start, end)}</mark>
          {text.slice(end)}
        </>
      )}
    </div>
  );
};
