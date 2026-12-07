<div align="center">
<a href="https://camply.rocks">
  <img src="src/frontend/public/branding/camply-horizontal.svg" width="400" alt="camply">
</a>
</div>

camply checks campgrounds for openings on your travel dates. When a site opens up, camply can send you an alert with a link to book through the reservation service, such as Recreation.gov.

## Use the web app

Open **[camply.rocks](https://camply.rocks)** and find a campground. Choose your dates, save a scan, and set up notifications in your account settings. The [web app guide](docs/using-camply.md) walks through each step.

## Search from your terminal

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, try searching Recreation.gov for campgrounds with Yosemite in the name. You can run this without an account or server.

```bash
uvx --from git+https://github.com/juftin/camply-web camply campgrounds --search Yosemite
```

See the [command-line guide](docs/cli.md) to watch for openings at a campground you find.

## Run your own instance

Run the web app on your computer with uv.

```bash
uvx --from "camply-web[server] @ git+https://github.com/juftin/camply-web" camply serve
```

Open <http://127.0.0.1:8000> and choose **Sync Providers** in **Admin Operations** to load the campground list. Follow the [self-hosting guide](docs/self-hosting/index.md) for deployment options and enable [authentication](docs/self-hosting/configuration.md#authentication) before sharing your instance.

## About this repository

This is the development repository for camply v2. The v2 command line and configuration have breaking changes from v1. When v2 is stable, development will move back to [juftin/camply](https://github.com/juftin/camply) and the package name will change from `camply-web` to `camply`.

## Documentation

Read the full documentation at [camply.rocks/docs](https://camply.rocks/docs/). On a self-hosted instance, open `/docs/`.

For development setup and pull requests, see the [contributing guide](docs/CONTRIBUTING.md) and the [technical documentation](docs/technical/index.md).
