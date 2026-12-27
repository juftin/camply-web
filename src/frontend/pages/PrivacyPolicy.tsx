import { Link } from "react-router-dom";

export function PrivacyPolicy() {
  return (
    <div className="container mx-auto py-12 px-4 max-w-4xl">
      <h1 className="text-3xl font-bold sm:text-4xl mb-8">
        <span className="text-brand-heading">Privacy</span> Policy
      </h1>
      <div className="prose max-w-none break-words dark:prose-invert sm:prose-lg">
        <p className="text-muted-foreground mb-8">
          <strong>Last updated:</strong> December 2026
        </p>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">Introduction</h2>
          <p className="mb-4">
            At camply, we respect your privacy and are committed to protecting
            your personal data. This privacy policy explains how we collect,
            use, and safeguard your information when you use our campsite
            availability monitoring service.
          </p>
          <p className="mb-4 p-4 bg-primary/10 border border-primary/20 rounded-lg">
            <strong>Our Commitment:</strong> camply is a free service. We will{" "}
            <strong>never sell your personal data</strong> to third parties. Our
            mission is to help outdoor enthusiasts find campsites, and we are
            committed to operating ethically and transparently.
          </p>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">
            Information We Collect
          </h2>
          <h3 className="text-xl font-medium mb-3">Personal Information</h3>
          <ul className="list-disc list-inside mb-4 space-y-2">
            <li>Email address (for account creation and notifications)</li>
            <li>Name (to personalize your experience)</li>
            <li>Phone number (optional, for SMS notifications)</li>
            <li>Campground preferences and search criteria</li>
            <li>Support messages and replies linked to your account</li>
          </ul>

          <h3 className="text-xl font-medium mb-3">
            Automatically Collected Information
          </h3>
          <ul className="list-disc list-inside mb-4 space-y-2">
            <li>Usage data and interaction with our service</li>
            <li>Device information and browser type</li>
            <li>IP address and location data (general location only)</li>
            <li>Cookies and similar tracking technologies</li>
          </ul>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">
            How We Use Your Information
          </h2>
          <ul className="list-disc list-inside mb-4 space-y-2">
            <li>Monitor campsite availability based on your preferences</li>
            <li>Send notifications about available campsites</li>
            <li>Provide customer support and respond to inquiries</li>
            <li>Improve our service and develop new features</li>
            <li>Send important updates about our service</li>
            <li>Ensure the security and integrity of our platform</li>
          </ul>

          <p className="mb-4">
            Your selected Camply server stores your support threads. You and the
            server administrators can read them. Deleting your account removes
            your threads and replies from the server.
          </p>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">Information Sharing</h2>
          <p className="mb-4">
            <strong>We will never sell your personal data.</strong> We do not
            sell, trade, rent, or monetize your personal information in any way.
            We may share your information only in the following limited
            circumstances:
          </p>
          <ul className="list-disc list-inside mb-4 space-y-2">
            <li>With your explicit consent</li>
            <li>To comply with legal obligations or court orders</li>
            <li>To protect the safety and security of our users</li>
            <li>
              With essential service providers who help us operate our platform
              (email delivery, hosting) under strict confidentiality agreements
            </li>
          </ul>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">
            Mobile Push Notifications
          </h2>
          <p className="mb-4">
            If you enable notifications in the Camply mobile app, the app uses
            Camply’s hosted push relay whether you connect to Camply or to a
            self-hosted server. Your selected server creates each alert and
            stores a subscription address, your device’s public encryption key,
            and a subscription secret. It encrypts the alert before sending it.
            The private key used to decrypt the alert stays on your device.
          </p>
          <p className="mb-4">
            The relay stores a Firebase device token, your device platform, the
            selected server’s public sender key, and a hash used to authorize
            removal. The relay forwards encrypted alerts through Google Firebase
            Cloud Messaging and, on iOS, Apple Push Notification service. These
            services handle delivery metadata, such as timing and routing
            information. iOS also receives a generic alert. Your device decrypts
            the campsite alert.
          </p>
          <p className="mb-4">
            You can remove your device in Camply’s notification settings.
            Removing it on the registered device also asks the relay to delete
            the registration. If the relay registration isn’t revoked, it
            expires 180 days after it was issued. Your selected server cleans up
            expired mobile registrations after 30 days, or after 210 days from
            enrollment when it hasn’t recorded an expiry.
          </p>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">Data Security</h2>
          <p className="mb-4">
            We implement appropriate technical and organizational measures to
            protect your personal data against unauthorized access, alteration,
            disclosure, or destruction. However, no internet-based service can
            be 100% secure.
          </p>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">Your Rights</h2>
          <p className="mb-4">You have the right to:</p>
          <ul className="list-disc list-inside mb-4 space-y-2">
            <li>Access your personal data</li>
            <li>Correct inaccurate or incomplete data</li>
            <li>
              <a
                href="#account-deletion"
                className="text-primary-ink hover:text-primary-ink/80 underline"
              >
                Delete your personal data
              </a>
            </li>
            <li>Object to processing of your data</li>
            <li>Data portability</li>
            <li>Withdraw consent at any time</li>
          </ul>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">Cookies</h2>
          <p className="mb-4">
            We use cookies and similar technologies to enhance your experience,
            remember your preferences, and analyze usage patterns. You can
            control cookie settings through your browser preferences.
          </p>
        </section>

        <section id="account-deletion" className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">
            Account and Data Deletion
          </h2>
          <p className="mb-4">
            You can permanently delete your Camply account and data at any time
            from{" "}
            <Link
              to="/profile"
              className="text-primary-ink hover:text-primary-ink/80 underline"
            >
              Profile
            </Link>
            . This includes accounts awaiting approval on an invite-only
            instance. Single-user instances with automatic login do not offer
            self-service deletion.
          </p>
          <p className="mb-4">
            Open <strong>Profile</strong> and select{" "}
            <strong>Delete account</strong>. Enter your email address to
            confirm. If your instance uses in-app password login, enter your
            current password as well.
          </p>
          <p className="mb-4">
            Deletion takes effect immediately. Camply deletes your account,
            active sessions, saved scans, notification settings, browser and
            mobile push subscriptions, pending alerts, and invitation requests
            for your email address.
          </p>
          <p className="mb-4">
            Camply keeps shared campground availability data, anonymized
            aggregate telemetry counters, and admin audit logs. In the audit
            log, a deleted administrator appears as{" "}
            <em>Deleted administrator</em>. Camply cannot remove alerts already
            delivered to Pushover, ntfy, or your device.
          </p>
          <p className="mb-4">
            On some Camply instances, deleting your account also removes your
            login at the same time. Otherwise, Camply deletes your Camply data
            and signs you out, while your login stays active with the sign-in
            provider. Signing in again creates a new empty Camply account.
            Contact your instance administrator if you also want your login
            removed.
          </p>
          <p className="mb-4">
            If you cannot access self-service deletion, or if you submitted an{" "}
            <Link
              to="/invite-only"
              className="text-primary-ink hover:text-primary-ink/80 underline"
            >
              invitation request
            </Link>{" "}
            without creating an account, email{" "}
            <a
              href="mailto:camply@juftin.com"
              className="text-primary-ink hover:text-primary-ink/80 underline"
            >
              camply@juftin.com
            </a>{" "}
            or use our{" "}
            <Link
              to="/contact"
              className="text-primary-ink hover:text-primary-ink/80 underline"
            >
              Contact page
            </Link>
            . An administrator will permanently delete your records.
          </p>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">Data Retention</h2>
          <p className="mb-4">
            We retain your personal data only as long as necessary to provide
            our services and fulfill the purposes outlined in this policy,
            unless a longer retention period is required by law. Deleting your
            account immediately removes your personal records. For external
            sign-in accounts, Camply stores a one-way hash of your sign-in user
            ID for up to 24 hours so older access tokens cannot recreate your
            account.
          </p>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">Children's Privacy</h2>
          <p className="mb-4">
            Our service is not intended for children under 13 years of age. We
            do not knowingly collect personal information from children under
            13.
          </p>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">
            Changes to This Policy
          </h2>
          <p className="mb-4">
            We may update this privacy policy from time to time. We will notify
            you of any material changes by posting the new policy on this page
            and updating the "Last updated" date.
          </p>
        </section>

        <section className="mb-8">
          <h2 className="text-2xl font-semibold mb-4">Contact Us</h2>
          <p className="mb-4">
            If you have any questions about this privacy policy or our data
            practices, please contact us at:
          </p>
          <ul className="list-none mb-4 space-y-1">
            <li>
              Email:{" "}
              <a
                href="mailto:camply@juftin.com"
                className="text-primary-ink hover:text-primary-ink/80"
              >
                camply@juftin.com
              </a>
            </li>
            <li>
              GitHub:{" "}
              <a
                href="https://github.com/juftin/camply-web"
                className="text-primary-ink hover:text-primary-ink/80"
              >
                github.com/juftin/camply-web
              </a>
            </li>
          </ul>
          <p className="mb-4 text-sm text-muted-foreground">
            As an open-source project, we welcome transparency and community
            feedback on our privacy practices.
          </p>
        </section>
      </div>
    </div>
  );
}
