# Specification

**Product.** Recruit Lens helps a recruiter check resumes against a job, with evidence, on their own
computer. People get accounts from an admin. Each account sees only its own data.

**Flow.** Job description, confirmed requirements, resumes, checklist with quotes, decision by a person.

**Rules**
1. A score never comes from a language model.
2. Generated text cites passages of that one resume. A sentence that does not match is dropped.
3. One candidate's text is never searched for, or shown with, another candidate.
4. An email is sent only after a person approved that exact text and pressed Send.
5. The app never rejects or advances anyone. A rejection needs a written reason.
6. Blind review hides names, contact details, colleges and files on the server.
7. Erasing a candidate removes the file, the text and everything made from it.
8. No paid service is needed.

**Results.** Strong, Partial, Limited evidence, Needs review. Strong is impossible while a must-have is
missing. A file that cannot be read well gets Needs review.

**Pages.** Home, How it works, Sign in, Jobs, Create job, Job overview, Edit job, Candidates, Add candidates,
Candidate, Compare, Interview, Pipeline, Email Center, Activity log, Settings.

**Roles.** Recruiter; admin, who also manages accounts; reviewer, who can read and give feedback but is not
offered yet because jobs cannot be shared.

**Not planned.** Training models, several companies in one install, connections to HR systems, calendars,
video, a phone app, reading scans.
