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
  tags = concat(RELEASE_VERSION == "latest" ? [
    "ghcr.io/juftin/camply-web:${substr(GITHUB_SHA, 0, 7)}",
  ] : [
    "ghcr.io/juftin/camply-web:v${split(".", RELEASE_VERSION)[0]}",
    "ghcr.io/juftin/camply-web:v${RELEASE_VERSION}",
    "ghcr.io/juftin/camply-web:${substr(GITHUB_SHA, 0, 7)}",
  ], PUBLISH_LATEST ? ["ghcr.io/juftin/camply-web:latest"] : [])
}

target "backend-push-bridge" {
  inherits = ["backend"]
  args = { CAMPLY_INSTALL_PUSH_BRIDGE = "1" }
  tags = concat(RELEASE_VERSION == "latest" ? [
    "ghcr.io/juftin/camply-web:${substr(GITHUB_SHA, 0, 7)}-push-bridge",
  ] : [
    "ghcr.io/juftin/camply-web:v${RELEASE_VERSION}-push-bridge",
  ], PUBLISH_LATEST ? ["ghcr.io/juftin/camply-web:latest-push-bridge"] : [])
}
