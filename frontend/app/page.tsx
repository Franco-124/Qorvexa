import Image from "next/image";

import { Button } from "@/components/ui/button";

const REPOSITORY_URL = "https://github.com/Franco-124/Qorvexa";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center gap-6 p-6 text-center">
      <Image src="/qorvexa-mark.svg" alt="" width={56} height={56} unoptimized priority />
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold">Qorvexa</h1>
        <p className="text-muted-foreground">
          The dashboard is under construction. The API is available under <code>/api/v1</code>.
        </p>
      </div>
      <Button asChild variant="outline">
        <a href={REPOSITORY_URL}>Follow the progress on GitHub</a>
      </Button>
    </main>
  );
}
