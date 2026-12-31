# Mobile alert routing and device recognition

- A distributed campground scan sends one alert per enabled method. Mobile App jobs target native registrations and Browser & PWA jobs target browser and PWA registrations, including when both methods are enabled.
- If a temporary lookup failure prevents Notification settings from identifying the current phone, returning to the app retries the lookup against the signed-in account and restores the device badge when the registration is verified.
