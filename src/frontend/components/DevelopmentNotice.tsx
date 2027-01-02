export function DevelopmentNotice({
  requestInstructions,
}: {
  requestInstructions: string;
}) {
  return (
    <>
      <p className="text-base text-muted-foreground">
        camply is in active development and isn’t fully ready for use yet.
      </p>
      <p className="break-words text-base text-muted-foreground">
        {requestInstructions}
      </p>
      <p className="text-sm text-muted-foreground">
        <a
          href="https://github.com/juftin/camply-web"
          className="font-medium text-primary-ink underline underline-offset-4"
        >
          Follow our progress on GitHub
        </a>
        .
      </p>
    </>
  );
}
