variable "RELEASE_VERSION" {
  default = "latest"
}

variable "GITHUB_SHA" {
  default = ""
}

variable "PUBLISH_LATEST" {
  default = true
}

target "backend" {
  args = {
    CAMPLY_BUILD_REVISION = GITHUB_SHA
  }

  tags = concat(RELEASE_VERSION == "latest" ? [
    "ghcr.io/juftin/camply-web:${substr(GITHUB_SHA, 0, 7)}",
  ] : [
    "ghcr.io/juftin/camply-web:v${split(".", RELEASE_VERSION)[0]}",
    "ghcr.io/juftin/camply-web:v${RELEASE_VERSION}",
    "ghcr.io/juftin/camply-web:${substr(GITHUB_SHA, 0, 7)}",
  ], PUBLISH_LATEST ? ["ghcr.io/juftin/camply-web:latest"] : [])
}
