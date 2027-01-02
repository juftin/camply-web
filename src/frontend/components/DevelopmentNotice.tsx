export function DevelopmentNotice() {
  return (
    <p className="text-sm text-muted-foreground">
      camply is in development and isn’t ready for use.{" "}
      <a
        href="https://github.com/juftin/camply-web"
        className="font-medium text-primary-ink underline underline-offset-4"
      >
        Follow our progress on GitHub
      </a>
    </p>
  );
}
