import React, { useState } from "react";
import { api } from "../../lib/api";
import { useAction } from "../../lib/queries";
import type { PassageResponse } from "../../types/api";
import { Button } from "../common/Button";
import { Section } from "../common/Page";
import { Cited, Quote, placeOf, type Place } from "./Quote";

export const Ask: React.FC<{ id: string; passages: PassageResponse[]; onOpen: (place: Place) => void }> = ({
  id,
  passages,
  onOpen,
}) => {
  const [question, setQuestion] = useState("");
  const ask = useAction((q: string) => api.ask(id, q));
  const open = (passageId: string) => {
    const passage = passages.find((p) => p.id === passageId);
    if (passage) onOpen(placeOf(passage));
  };
  const answer = ask.data;

  return (
    <Section title="Ask about this candidate">
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          ask.mutate(question.trim());
        }}
      >
        <textarea
          aria-label="Your question"
          rows={2}
          maxLength={500}
          placeholder="Has this person led a team?"
          className="field"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <Button type="submit" variant="secondary" busy={ask.isPending} disabled={question.trim().length < 3}>
          {ask.isPending ? "Reading the resume" : "Ask"}
        </Button>
      </form>
      <div aria-live="polite" className="mt-4 space-y-2 text-sm">
        {ask.isPending && <p className="text-muted">With AI on this computer an answer can take a minute or two.</p>}
        {answer && !ask.isPending && (
          <>
            <p className="font-medium">{ask.variables}</p>
            {!answer.found && <p>The resume says nothing about this that we could find.</p>}
            {answer.source === "template" && answer.found && (
              <p className="text-muted">These parts of the resume are the closest:</p>
            )}
            {answer.source === "template"
              ? answer.citations.map((c) => {
                  const passage = passages.find((p) => p.id === c.id);
                  return passage && <Quote key={c.id} place={placeOf(passage)} section={c.section} onOpen={onOpen} />;
                })
              : answer.statements.map((s) => (
                  <p key={s.text}>
                    <Cited text={s.text} citations={s.citations} passages={answer.citations} onOpen={open} />
                  </p>
                ))}
          </>
        )}
      </div>
    </Section>
  );
};
