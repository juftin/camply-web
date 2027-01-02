export function DevelopmentNotice() {
  return (
    <p className="text-sm text-muted-foreground">
      Camply is still in development, so some features may change during early
      access.{" "}
      <a
        href="https://github.com/juftin/camply-web"
        className="font-medium text-primary-ink underline underline-offset-4"
      >
        Follow our progress on GitHub
      </a>
    </p>
  );
}
