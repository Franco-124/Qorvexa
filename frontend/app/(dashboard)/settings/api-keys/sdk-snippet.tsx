import { CodeBlock } from "@/components/code-block";

const PYTHON = `from openai import OpenAI
from qorvexa import Client, instrument_openai

qx = Client()  # reads the two variables above
openai = instrument_openai(OpenAI(), qx)

with qx.trace("my-first-trace", agent="my-agent"):
    openai.chat.completions.create(
        model="gpt-6-luna",
        messages=[{"role": "user", "content": "Hello"}],
    )`;

export function SdkSnippet() {
  return (
    <section className="space-y-3">
      <h2 className="font-semibold">Send your first trace</h2>
      <CodeBlock
        label="Environment"
        code={`export QORVEXA_API_KEY="qvx_..."\nexport QORVEXA_ENDPOINT="http://localhost:8000"`}
      />
      <p className="text-sm text-muted-foreground">
        The endpoint is the address of the Qorvexa backend as your application sees it.
      </p>
      <CodeBlock label="Python" code={PYTHON} />
    </section>
  );
}
