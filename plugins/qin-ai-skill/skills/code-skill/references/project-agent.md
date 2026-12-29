# Project API and AI Agent template

For a project-owned API agent, start with both folders in `assets/project-agent/`. Place them side by side in the project's host package. Use the [credential rules](credentials.md) for the server-side callback. Load the private `.env` through the trusted runtime configuration loader before calling the API. For example, supply `credential=lambda: os.environ["OPENAI_API_KEY"]` and reject missing or blank input before opening a connection. Reuse a compatible client without a literal fallback. Preserve its public callers, billing permissions, quotas and metering. Keep credentials, live prompts, submitted evidence and operational state out of the global Skill.

| Owner | Adaptation |
| --- | --- |
| [AIAPI transport](../assets/project-agent/AIAPI/vision.py) | Use the project's approved credential callback and model. The example accepts text and PNG or JPEG bytes and returns structured JSON. No tools or redirects. |
| [AIAgent workflow](../assets/project-agent/AIAgent/workflow.py) | Keep the folder layout. Define the named steps, order, completion conditions and response validation for the job. |
| [Agent instructions](../assets/project-agent/AIAgent/instructions.md) | State role, evidence boundaries and output rules. Keep [review](../assets/project-agent/AIAgent/review.md) and [verification](../assets/project-agent/AIAgent/verify.md) prompts separate. Replace these example procedures when the business task differs. |
| Project adapter | Read only approved inputs. Apply the domain policy and strict schema. Own durable jobs, recovery, findings, human approval and delivery. |

For the two-pass example, construct trusted instructions with `workflow.instructions("review", policy)`. Call `vision.request_json` with keyword arguments `credential`, `model`, `instructions`, `text`, `schema` and `images`. Validate the returned image indexes against the exact batch and require findings with location, evidence and suggestion. Send disputed proposals and the same evidence into an independent verify request. Check for one reasoned decision per proposal. Both passes use the project's API agent. Never silently switch to an interactive assistant, another credential owner or a different model.

Keep untrusted content in the evidence payload. Reject unexpected files, private fields, incomplete responses and failed calls. Bind approval to the exact target, input digests and effective instructions. A single-file result covers only that file. A new release needs full coverage. Mutating operations require their own authorization and a fresh check at the writer.

Test a supported case, a deliberate mismatch, missing credentials, incomplete coverage and a changed input after approval. Verify the project and packaged copies with synthetic data before sending approved real inputs.
