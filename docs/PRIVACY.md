# Privacy

Qorvexa runs on your infrastructure, and the data stays there. It has no account, no usage statistics and no connection to its
maintainers. By default it stores numbers and names of steps, not what your users write.

## What the SDK sends

It sends this to the address in `QORVEXA_ENDPOINT`, and nowhere else:

| Data | Example |
|---|---|
| Identifiers and names of traces and steps | `answer-question`, `find-order` |
| Agent, workflow and environment | `support-agent`, `production` |
| Start, duration and result | `1250 ms`, `success` |
| Provider, model and tokens of each LLM call | `openai`, `gpt-5.4-mini`, 1,000 in, 500 out |
| **Class and message of errors** | `TimeoutError`, `no answer after 2 s` |
| `metadata` and events that your code adds | `{"channel": "chat"}` |
| Name and version of the SDK | `qorvexa-python 0.1.0` |

It never sends the keys of your providers, environment variables, source code or stack traces.

**Your code decides three of them.** Names, metadata and error messages can contain personal data if you put it there. An error
message is stored up to 2,048 characters even without content capture, and some libraries write the rejected value in it. To
store only its class, catch the exception inside the step and call `step.set_error("ValidationError")`.

## Store prompts and answers

They are only stored when **both** settings are on, so neither a change in the code nor one in the dashboard is enough
([ADR 0008](adr/0008-content-capture-double-opt-in.md)):

1. In the application: `Client(capture_content=True)` or `QORVEXA_CAPTURE_CONTENT=true`.
2. In the dashboard: the content setting of the project, under **Settings > General**.

With only the first one, the SDK sends the content and the backend discards it before it stores the call. Each input and each
output is cut at 32,000 characters. Turning a setting off does not delete what is already stored.

## How long it is kept

Telemetry is deleted 30 days after its trace started. Change it for all projects with `QORVEXA_RETENTION_DAYS`, or for one under
**Settings > General**. The deletion runs once a day.

Backups are yours: a deleted trace is still in the copies that you made before.

## Delete data

- **A project:** **Settings > Projects**. Its keys stop working at once, and its telemetry is deleted in the next daily run.
- **The traces of one person:** there is no button. If you store an identifier in the metadata, delete them in the database:

  ```bash
  docker compose exec -T postgres psql -U qorvexa -v ON_ERROR_STOP=1 --single-transaction <<'SQL'
  CREATE TEMP TABLE found AS SELECT DISTINCT project_id, trace_id FROM spans
    WHERE metadata @> '{"user_id": "u-1042"}';
  DELETE FROM span_events USING found f
    WHERE span_events.project_id = f.project_id AND span_events.trace_id = f.trace_id;
  DELETE FROM spans USING found f WHERE spans.project_id = f.project_id AND spans.trace_id = f.trace_id;
  DELETE FROM traces USING found f WHERE traces.project_id = f.project_id AND traces.trace_id = f.trace_id;
  SQL
  ```

  It deletes the whole traces, with their steps and events.
- **Everything:** `docker compose down --volumes`.

## Who can see it

The admin sees all the projects. An API key can only write, and only in its own project. Keys and sessions are stored as
hashes, and the password with Argon2. The logs have identifiers, never prompts, metadata, passwords or keys.

## What you are responsible for

As the operator you decide who reaches the machine. Use [TLS](DEPLOYMENT.md#4-open-it-to-a-network) when it is open to a network,
protect the backups and `.env`, and tell your users what you store if the law asks for it. PostgreSQL does not encrypt its files, so
encrypt the disk if you need that.

To report a vulnerability, see [SECURITY.md](../SECURITY.md).
