import { ArrowLeft, Download, ExternalLink, ShieldCheck } from "lucide-react";
import { Link } from "react-router";

export const LEGAL_VERSION = "2026-09-24";

export type LegalDocument =
    | "terms"
    | "privacy"
    | "cookies"
    | "acceptable-use"
    | "pwa-help";

type Section = { title: string; paragraphs?: string[]; bullets?: string[] };

const documents: Record<LegalDocument, { title: string; summary: string; sections: Section[] }> = {
    terms: {
        title: "Terms of Service",
        summary: "The agreement governing access to and use of DukaOS.",
        sections: [
            { title: "1. Agreement and provider", paragraphs: ["These Terms form a binding agreement between the person or organisation using DukaOS (“Customer”, “you”) and the DukaOS provider identified in your subscription, invoice, order form or deployment agreement (“Provider”, “we”). By creating an account, accepting an order, or using the service, you confirm that you have authority to bind the Customer and accept these Terms."] },
            { title: "2. The service", paragraphs: ["DukaOS is business-management software that may include point of sale, inventory, customers, accounting, reporting, human resources, payments and related features. Features may depend on your plan, configuration, integrations and location."], bullets: ["You remain responsible for business decisions, statutory filings, tax treatment, payroll decisions and the accuracy of records entered into DukaOS.", "DukaOS is not legal, tax, accounting, employment or financial advice.", "Preview, beta or third-party features may be changed or withdrawn."] },
            { title: "3. Accounts and authorised users", paragraphs: ["You must provide accurate registration information, keep credentials confidential, assign appropriate roles, promptly remove access for former staff and notify the Provider of suspected compromise. Activity performed through your authorised accounts is treated as Customer activity unless caused by the Provider’s breach."] },
            { title: "4. Customer data", paragraphs: ["You retain ownership of data submitted to the service. You authorise the Provider and its vetted service providers to host, process, transmit, back up and otherwise use that data only to deliver, secure, support and improve the service, comply with law, and follow your documented instructions."], bullets: ["You must have a lawful basis and any required notices or consents for personal data you enter.", "You are responsible for exports and backups required by your internal policies unless your agreement says otherwise.", "Aggregated or irreversibly de-identified information may be used to operate and improve the service."] },
            { title: "5. Fees, taxes and changes", paragraphs: ["Fees, billing cycles, taxes, renewal and cancellation terms are those shown in your applicable order, invoice or subscription notice. We will disclose material charges before they apply. Failure to pay undisputed amounts may result in restricted access after reasonable notice, subject to applicable law."] },
            { title: "6. Availability, updates and PWA operation", paragraphs: ["DukaOS may be installed as a Progressive Web App. Installation does not make all functions available offline. Live sales, payments, stock, payroll, accounting and synchronisation may require a secure internet connection. We may deploy security, reliability and feature updates automatically."], bullets: ["Scheduled or emergency maintenance may temporarily interrupt service.", "You must use supported browsers, devices and operating systems and install security updates.", "Mobile networks, devices, M-PESA, banks and other third-party services are outside our direct control."] },
            { title: "7. Acceptable use", paragraphs: ["You must comply with the Acceptable Use Policy. You may not misuse the service, bypass controls, disrupt other users, introduce malicious code, scrape without permission, or use DukaOS for unlawful, deceptive or abusive activity."] },
            { title: "8. Intellectual property", paragraphs: ["The Provider and its licensors retain all rights in DukaOS, its software, design, documentation, trademarks and improvements. You receive a limited, non-exclusive, non-transferable right to use the service during your authorised subscription. Feedback may be used without restriction, but we will not identify you publicly without permission."] },
            { title: "9. Suspension and termination", paragraphs: ["We may suspend access where reasonably necessary to address a security risk, unlawful use, material breach or overdue undisputed fees. Where practical, we will give notice and an opportunity to remedy. On termination, access ends and data will be handled under your agreement, the Privacy Policy and applicable retention law."] },
            { title: "10. Warranties and liability", paragraphs: ["The service is provided with reasonable skill and care. Except for rights that cannot lawfully be excluded, DukaOS is provided on an “as available” basis and we do not guarantee uninterrupted operation or that every configuration will meet every business requirement. Neither party is liable for indirect, special or consequential loss to the extent permitted by law. Any contractual liability cap stated in your order or subscription agreement applies; nothing excludes liability that cannot legally be limited, including fraud or wilful misconduct."] },
            { title: "11. Governing law and disputes", paragraphs: ["These Terms are governed by the laws of Kenya unless your signed agreement states otherwise. The parties should first attempt in good faith to resolve a dispute through written notice and discussion. Courts or another dispute process specified in your agreement retain jurisdiction."] },
            { title: "12. Changes and contact", paragraphs: ["We may update these Terms for legal, security or service changes. Material changes will be communicated through the service or your registered contact and will state their effective date. Questions or formal notices should be sent through the support contact identified in your account, invoice or deployment agreement."] },
        ],
    },
    privacy: {
        title: "Privacy Policy",
        summary: "How DukaOS handles personal data and protects privacy.",
        sections: [
            { title: "1. Scope and roles", paragraphs: ["This Policy applies to personal data processed through DukaOS. The Provider is generally a data processor when handling customer, employee, supplier or transaction data on behalf of a Customer. The Customer is generally the data controller for that data. The Provider may act as controller for account administration, billing, security, support and service communications."] },
            { title: "2. Information processed", bullets: ["Account and identity data, such as names, phone numbers, usernames, roles and business details.", "Business records entered by authorised users, including customer, supplier, employee, product, sale, payment and accounting information.", "Device, browser, IP address, authentication, audit, error and security events.", "Support communications and subscription or billing information.", "PWA installation state, essential local storage and cached static application files."] },
            { title: "3. Purposes and lawful bases", paragraphs: ["Data is processed to provide and secure the service, authenticate users, maintain audit records, support customers, process subscriptions, prevent fraud, meet legal duties and improve reliability. Depending on context, processing is based on performance of a contract, compliance with law, legitimate interests, consent, or the Customer’s lawful instructions."] },
            { title: "4. Sharing and international processing", paragraphs: ["Data may be shared with authorised Customer administrators, contracted hosting, communications, payment, monitoring and support providers, professional advisers, and public authorities where legally required. Providers receive only the access needed for their function and must protect the data. If data is transferred across borders, appropriate legal and security safeguards should be used."] },
            { title: "5. Retention", paragraphs: ["Personal data is kept only as long as needed for the service, legal obligations, security, dispute resolution and legitimate business records. Customers control retention of their operational records subject to law and contract. Backups may persist for a limited recovery cycle before secure deletion or overwrite."] },
            { title: "6. Security", paragraphs: ["We use role-based access, authentication controls, encryption where appropriate, audit trails, backups and operational safeguards. No system is risk-free. Customers must secure devices, assign least-privilege access, review staff accounts and report suspected incidents promptly."] },
            { title: "7. Your rights", paragraphs: ["Subject to Kenyan law, individuals may request information about processing and seek access, correction, deletion, restriction, objection, portability, or withdrawal of consent where applicable. Requests concerning data controlled by a DukaOS Customer should first be directed to that Customer. The Provider will assist as required. You may also complain to Kenya’s Office of the Data Protection Commissioner."], bullets: ["Identity may be verified before a request is completed.", "Some records may be retained where law or legitimate legal claims require it.", "Requests can be submitted through the support contact in your account or deployment agreement."] },
            { title: "8. Children", paragraphs: ["DukaOS is a business service and is not directed to children. Customers must not enter children’s data unless they have a lawful business need, appropriate authority and all protections required by law."] },
            { title: "9. Changes", paragraphs: ["We may update this Policy to reflect service or legal changes. The current version and effective date will remain available in DukaOS. Material changes will be communicated through appropriate channels."] },
        ],
    },
    cookies: {
        title: "Cookie & Device Storage Policy",
        summary: "The essential browser storage used by the DukaOS web application.",
        sections: [
            { title: "1. Current storage use", paragraphs: ["DukaOS currently uses essential browser storage to keep users signed in, protect sessions, remember necessary application state and support PWA installation. It does not currently use advertising cookies or cross-site behavioural tracking."] },
            { title: "2. Technologies", bullets: ["Local storage may retain authentication tokens and essential user/session information.", "HTTP cookies may be used by configured authentication or security services.", "The service worker caches static application files, icons and the offline page. API responses and live business records are deliberately excluded from the PWA cache.", "Browser-managed PWA data records whether the application is installed and supports updates."] },
            { title: "3. Your choices", paragraphs: ["Essential storage is necessary for sign-in and core operation. You can clear site data or uninstall the PWA using browser or device settings, but doing so signs you out and removes offline static files. If optional analytics or marketing technologies are introduced, this Policy and the consent controls will be updated before they are used where consent is required."] },
        ],
    },
    "acceptable-use": {
        title: "Acceptable Use Policy",
        summary: "Rules that protect DukaOS, its customers and their data.",
        sections: [
            { title: "Permitted use", paragraphs: ["Use DukaOS only for legitimate business purposes, within your authorised account, subscription and applicable law. Account owners must ensure staff understand these rules."] },
            { title: "Prohibited conduct", bullets: ["Illegal, fraudulent, deceptive, discriminatory, harassing or rights-infringing activity.", "Uploading malware, exploiting vulnerabilities, disrupting service, excessive automated traffic or unauthorised security testing.", "Accessing another business, branch, account or record without authority.", "Reverse engineering, copying, reselling or sublicensing except where expressly permitted.", "Circumventing permissions, audit trails, payment controls, usage limits or security mechanisms.", "Entering data without a lawful basis or using DukaOS to send unsolicited communications.", "Sharing credentials or using another person’s identity."] },
            { title: "Enforcement", paragraphs: ["We may investigate suspected abuse and take proportionate action, including limiting traffic, suspending affected access, preserving evidence or notifying competent authorities where required. Where safe and lawful, we will notify the Customer and allow remediation."] },
        ],
    },
    "pwa-help": {
        title: "Install, Updates & Offline Use",
        summary: "How the DukaOS Progressive Web App works on supported devices.",
        sections: [
            { title: "Install DukaOS", bullets: ["Chrome or Edge on Windows, macOS, Linux, Android or ChromeOS: select “Install app” in DukaOS or in the browser menu.", "Safari on iPhone or iPad: tap Share, choose “Add to Home Screen”, then tap Add.", "Safari on supported Mac versions: use the browser’s Add to Dock option."] },
            { title: "Updates", paragraphs: ["DukaOS checks for a new application version and displays an update notice when one is ready. Complete or save active work before applying an update. Security and compatibility updates should not be postponed unnecessarily."] },
            { title: "Offline behaviour", paragraphs: ["The PWA provides a safe offline screen and may load previously cached interface assets. Live business functions—including sales completion, payment processing, stock changes, accounting, payroll and synchronisation—require connectivity unless a feature explicitly states otherwise. DukaOS does not cache API responses containing business data in the service worker."] },
            { title: "Uninstall or reset", paragraphs: ["Use your operating system or browser’s app settings to uninstall DukaOS. Clearing site data signs you out, removes cached assets and may remove unsynchronised browser-only state. It does not automatically delete records stored on the DukaOS server; contact your account administrator for data requests."] },
        ],
    },
};

export function LegalLinks({ className = "" }: { className?: string }) {
    return (
        <nav className={`legal-links ${className}`} aria-label="Legal and support">
            <Link to="/terms">Terms</Link>
            <Link to="/privacy">Privacy</Link>
            <Link to="/cookies">Cookies</Link>
            <Link to="/acceptable-use">Acceptable use</Link>
            <Link to="/pwa-help">Install help</Link>
        </nav>
    );
}

export function LegalPage({ document }: { document: LegalDocument }) {
    const content = documents[document];
    return (
        <main className="legal-page">
            <header className="legal-header">
                <Link to="/" className="legal-brand"><span>D</span>DukaOS</Link>
                <Link to="/login" className="legal-back"><ArrowLeft size={16} /> Back to sign in</Link>
            </header>
            <article className="legal-document">
                <div className="legal-title-block">
                    <div className="legal-title-icon">{document === "pwa-help" ? <Download size={22} /> : <ShieldCheck size={22} />}</div>
                    <div><h1>{content.title}</h1><p>{content.summary}</p></div>
                </div>
                <div className="legal-effective">Effective 24 September 2026 · Version {LEGAL_VERSION}</div>
                {content.sections.map((section) => (
                    <section key={section.title}>
                        <h2>{section.title}</h2>
                        {section.paragraphs?.map((paragraph) => <p key={paragraph}>{paragraph}</p>)}
                        {section.bullets && <ul>{section.bullets.map((bullet) => <li key={bullet}>{bullet}</li>)}</ul>}
                    </section>
                ))}
                {document === "privacy" && (
                    <p className="legal-reference">Privacy regulator: <a href="https://www.odpc.go.ke/" target="_blank" rel="noreferrer">Office of the Data Protection Commissioner <ExternalLink size={13} /></a></p>
                )}
            </article>
            <footer className="legal-footer"><LegalLinks /><p>© {new Date().getFullYear()} DukaOS. Business management software.</p></footer>
        </main>
    );
}
