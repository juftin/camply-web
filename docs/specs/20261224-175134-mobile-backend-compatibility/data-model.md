# State and Ownership

| State                  | Owner                                 | Identity and lifecycle                                                                                                                                                                            |
| ---------------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Server selection       | Local shell                           | Normalized HTTPS base URL including path prefix. Migrate the existing valid address from `camply-mobile-server`. Use a new selection generation on switch.                                        |
| Web session            | Selected deployment                   | Use browser session state and normal sign-in. Keep WebView state isolated across deployments, including two paths on one origin. Cancel old authentication and navigation on switch.              |
| Web document           | Remote WebView                        | Bind to selection, top-level origin, and document generation. Rotate on top-level navigation. Invalidate outstanding messages on replacement.                                                     |
| Native push enrollment | Installed app and selected deployment | Bind to normalized deployment, authenticated account, subscription ID, and registration generation. Keep keys and relay credentials in trusted code. Revoke or queue old registrations on switch. |
| Pending alert tap      | Installed app                         | Bind destination to deployment, account, and registration generation. Hold until a current authenticated document can consume it. Missing or mismatched identity opens only safe app UI.          |

The deployment remains authoritative for its sessions, scans, and subscription
rows. A document-supplied account identifier alone does not authorize a
device registration or release a pending tap.
