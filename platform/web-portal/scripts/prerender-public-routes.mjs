import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const scriptDirectory = dirname(fileURLToPath(import.meta.url))
const outputDirectory = resolve(scriptDirectory, '../dist')
const htmlPath = join(outputDirectory, 'index.html')
const baseHtml = await readFile(htmlPath, 'utf8')

const pages = {
  '/': ['Shopnoltd | Digital Services, Domains & Business Tools', 'Explore Shopnoltd digital services, domain registration, business tools, data collection, communication, and workspace applications.'],
  '/about': ['About Shopnoltd | Our Platform and Services', 'Learn about Shopnoltd and its digital platform for domains, business tools, data workflows, communication, and online services.'],
  '/services': ['Shopnoltd Services | Digital and Business Tools', 'Explore Shopnoltd services for domain registration, data collection, business applications, communication, and connected platforms.'],
  '/pricing': ['Shopnoltd Pricing | Plan Information', 'Review the latest plan and service information shown on Shopnoltd. Confirm availability, billing terms, and the final amount before making a purchase.'],
  '/contact': ['Contact Shopnoltd | Support and Inquiries', 'Contact Shopnoltd for questions about the platform, services, domain registration, and business tools.'],
  '/privacy': ['Privacy Policy | Shopnoltd', 'Read how Shopnoltd handles information and privacy when you use its website and digital services.'],
  '/terms': ['Terms of Service | Shopnoltd', 'Review the terms and conditions for using the Shopnoltd website and digital services.'],
  '/blog': ['Shopnoltd Blog | Guides and Updates', 'Read Shopnoltd guides, practical tips, and platform updates about digital services and business tools.'],
  '/profiles': ['Shopnoltd Profiles | Professional and Business Profiles', 'Explore Shopnoltd public professional and business profiles, including data management and interior design services.'],
  '/profile/data-management': ['Data Management Services and Profile | Shopnoltd', 'Explore data management, research, statistics, databases, survey systems, ETL, and analysis services.'],
  '/profile/interior-business': ['Shopno Interior Design & Decoration | Shopnoltd', 'Explore residential, corporate, retail, and commercial interior design, renovation, and decoration services.'],
  '/plugins': ['Shopnoltd Plugins | Integrations and Tools', 'Explore available Shopnoltd plugins, integrations, and tools for extending your digital workspace.'],
  '/downloads': ['Shopnoltd Downloads | Official Applications', 'Find official Shopnoltd applications and downloads for supported devices and operating systems.'],
  '/phone': ['Shopnoltd Phone | Business Calling and Meetings', 'Explore Shopnoltd Phone information for business calling, team communication, and meetings.'],
  '/domain-registration': ['Domain Registration | Shopnoltd', 'Search for a Shopnoltd subdomain and learn how to register and manage your online address.'],
  '/affiliate': ['Shopnoltd Affiliate & Tools | Partner Resources', 'Explore Shopnoltd affiliate information and available tools for partners and users.'],
  '/login': ['Sign in to Shopnoltd | Secure Account Access', 'Sign in securely to your Shopnoltd account. If this browser cannot run the sign-in application, use a supported browser on another device.'],
  '/callback': ['Completing sign in | Shopnoltd', 'Shopnoltd is completing secure sign in. If this page remains unchanged, return to login and use a supported browser.'],
}

const staticBodies = {
  '/': `
    <main>
      <h1>Shopnoltd — Digital Services, Domains &amp; Business Tools</h1>
      <p>Shopnoltd is a digital workspace for people and small businesses looking to manage online services from one place. The platform brings together domain registration, business and workflow resources, data-related services, communication options, and connected applications.</p>
      <section aria-labelledby="shopnoltd-overview">
        <h2 id="shopnoltd-overview">A practical starting point for your digital work</h2>
        <p>Start by identifying the task you need to complete. If you need an online address, visit domain registration to check the available Shopnoltd subdomains and review the registration details before confirming. If you are comparing workspace services, browse the services directory and pricing information first.</p>
        <p>For research and information workflows, Shopnoltd provides public information about data management, survey systems, statistics, databases, and analysis services. The public profile explains the scope of this work and provides a way to make an inquiry.</p>
      </section>
      <section aria-labelledby="shopnoltd-tools">
        <h2 id="shopnoltd-tools">Explore services and resources</h2>
        <ul>
          <li><a href="/services/">Services and business tools</a> — review the service catalogue and follow the relevant product or workspace link.</li>
          <li><a href="/domain-registration/">Domain registration</a> — check an address, review availability, and confirm the terms shown during registration.</li>
          <li><a href="/pricing/">Pricing and plans</a> — compare the plan information displayed and verify the final amount at checkout.</li>
          <li><a href="/profile/data-management/">Data management profile</a> — learn about research, survey design, databases, and reporting support.</li>
          <li><a href="/plugins/">Plugins and integrations</a> — review options for extending a workflow with supported connections.</li>
          <li><a href="/phone/">Phone and communication</a> — read about calling, meetings, and team communication options.</li>
          <li><a href="/downloads/">Downloads</a> — check official application information and supported-device details.</li>
          <li><a href="/blog/">Guides and updates</a> — find practical information about the platform and its services.</li>
        </ul>
      </section>
      <section aria-labelledby="shopnoltd-how-to-start">
        <h2 id="shopnoltd-how-to-start">How to get started</h2>
        <ol>
          <li>Browse the service directory and open the page that matches your goal.</li>
          <li>Read the relevant service, plan, and availability details before creating an account or placing an order.</li>
          <li>Sign in when a service requires an account, and grant third-party integrations only the permissions you intend to use.</li>
          <li>For questions about a service, account, or partnership, use the <a href="/contact/">Contact Shopnoltd</a> page.</li>
        </ol>
        <p>Feature availability can vary by service and may require sign-in, configuration, or an external provider connection. A catalogue entry is not a guarantee that every integration is enabled for every account. Check the individual service page for its current requirements and status.</p>
      </section>
      <section aria-labelledby="shopnoltd-trust">
        <h2 id="shopnoltd-trust">Service information and support</h2>
        <p>Before registering a domain or paying for a plan, review the applicable terms, privacy information, availability, currency, billing period, and final payable amount displayed at checkout. Do not send passwords or payment credentials through a general contact message.</p>
        <p>Learn more about <a href="/about/">Shopnoltd</a>, review the <a href="/privacy/">Privacy Policy</a> and <a href="/terms/">Terms of Service</a>, or contact the team with a specific question. These pages help visitors understand the platform before deciding whether a service meets their needs.</p>
      </section>
    </main>`,
  '/pricing': `
    <main>
      <h1>Shopnoltd Pricing and Plan Information</h1>
      <p>Plan availability, prices, included features, billing periods, and support options can change. Use the current plan details shown inside Shopnoltd and verify the currency, renewal terms, taxes, fees, and final payable amount before confirming any purchase.</p>
      <section>
        <h2>Before choosing a plan</h2>
        <ul>
          <li>Check which features are currently available for your account.</li>
          <li>Review user, storage, and usage limits displayed for the selected plan.</li>
          <li>Confirm the billing period and renewal terms.</li>
          <li>Do not treat a plan description as proof that a payment or subscription is active.</li>
        </ul>
      </section>
      <p><a href="/services/">Explore services</a> · <a href="/contact/">Contact Shopnoltd</a></p>
    </main>`,
  '/about': `<main><h1>About Shopnoltd</h1><p>Shopnoltd provides information about digital services, domain-related options, business resources, data workflows, communication, and workspace applications.</p><section><h2>Explore the platform</h2><p>Use the service pages to review the information currently published for each area. Availability and functionality may vary by service and account; check the relevant page or contact Shopnoltd before relying on a feature.</p><ul><li>Domain and online address information</li><li>Data collection and management resources</li><li>Business applications and plugin information</li><li>Communication and workspace resources</li></ul></section><p><a href="/services/">Explore services</a> · <a href="/pricing/">Plan information</a> · <a href="/contact/">Contact Shopnoltd</a></p></main>`,
  '/services': `<main><h1>Shopnoltd Services</h1><p>Shopnoltd offers connected digital services for individuals and small businesses. Each service works on its own and together with the rest of the platform.</p><section><h2>Domain registration</h2><p>Search for an available subdomain and register an online address for your project. <a href=/domain-registration>Learn about domain registration</a>.</p></section><section><h2>Data collection and management</h2><p>Create forms and surveys, collect responses, and organise results. See the <a href=/profile/data-management>data management profile</a> for research, statistics, database, and analysis services.</p></section><section><h2>Business tools and plugins</h2><p>Extend your workspace with integrations and business applications. <a href=/plugins>Browse plugins</a>.</p></section><section><h2>Communication</h2><p>Use business calling and meetings for team communication. <a href=/phone>Read about Shopnoltd Phone</a>.</p></section><p><a href=/pricing>Compare plans</a> | <a href=/contact>Ask a question</a></p></main>`,
  '/contact': `<main><h1>Contact Shopnoltd</h1><p>Get in touch with Shopnoltd about the platform, services, domain registration, or business tools.</p><section><h2>How we can help</h2><ul><li>Questions about services and plans</li><li>Help with domain registration</li><li>Support for your account and workspace</li><li>Partnership and affiliate inquiries</li></ul><p>Use the contact options on this page to send your message. Include the service name and what you were trying to do so we can respond usefully.</p></section><p><a href=/services>Services</a> | <a href=/pricing>Pricing</a> | <a href=/privacy>Privacy Policy</a></p></main>`,
  '/privacy': `<main><h1>Privacy Information</h1><p>For accurate information about data collection, account information, cookies, third-party services, retention, and privacy requests, read the current Privacy Policy published by Shopnoltd.</p><p>This search landing page is a short directory description and does not replace the full policy or create additional privacy commitments.</p><p><a href="/contact/">Contact Shopnoltd</a> · <a href="/terms/">Terms of Service</a></p></main>`,
  '/terms': `<main><h1>Terms of Service</h1><p>Read the current Terms of Service published by Shopnoltd for the conditions that apply to website use, accounts, services, purchases, and other applicable matters.</p><p>This search landing page is a directory description only; the full published terms govern where applicable.</p><p><a href="/privacy/">Privacy information</a> · <a href="/contact/">Contact Shopnoltd</a></p></main>`,
  '/blog': `<main><h1>Shopnoltd Blog</h1><p>Guides, practical tips, and platform updates about digital services and business tools.</p><section><h2>Popular starting points</h2><ul><li><a href=/services>Overview of Shopnoltd services</a></li><li><a href=/domain-registration>How domain registration works</a></li><li><a href=/pricing>Choosing the right plan</a></li></ul></section><p>New articles are published here as they are ready. <a href=/contact>Contact us</a> with topics you would like covered.</p></main>`,
  '/profiles': `<main><h1>Shopnoltd Profiles</h1><p>Public professional and business profiles available on the Shopnoltd platform.</p><ul><li><a href=/profile/data-management>Data management services</a>: research, statistics, databases, survey systems, ETL, and analysis.</li><li><a href=/profile/interior-business>Shopno Interior Design and Decoration</a>: residential, corporate, retail, and commercial interiors.</li></ul><p><a href=/services>All services</a> | <a href=/contact>Contact</a></p></main>`,
  '/profile/data-management': `<main><h1>Data Management Services</h1><p>Professional support for turning raw data into reliable results, covering research design, statistics, databases, and survey systems.</p><section><h2>Services</h2><ul><li>Research and survey design</li><li>Statistical analysis and reporting</li><li>Database design and management</li><li>Survey and data collection systems</li><li>ETL: extracting, cleaning, and loading data</li></ul></section><p><a href=/profiles>All profiles</a> | <a href=/contact>Contact us to discuss your project</a></p></main>`,
  '/profile/interior-business': `<main><h1>Shopno Interior Design and Decoration</h1><p>Interior design, renovation, and decoration services for homes and businesses.</p><section><h2>Services</h2><ul><li>Residential interior design</li><li>Corporate and office interiors</li><li>Retail and commercial spaces</li><li>Renovation and decoration</li></ul></section><p><a href=/profiles>All profiles</a> | <a href=/contact>Contact us about your space</a></p></main>`,
  '/plugins': `<main><h1>Shopnoltd Plugins</h1><p>Plugins and integrations extend your Shopnoltd workspace with additional tools, so you can connect the services you already use.</p><section><h2>Using plugins</h2><p>Browse the available plugins on this page and enable the ones that fit your workflow. Plugin availability can depend on your plan.</p></section><p><a href=/pricing>View plans</a> | <a href=/services>Services</a> | <a href=/contact>Ask about an integration</a></p></main>`,
  '/downloads': `<main><h1>Shopnoltd Downloads</h1><p>Official Shopnoltd applications for supported devices and operating systems.</p><section><h2>Getting the apps</h2><p>Download applications only from this page to make sure you receive the official version. Check the listed device and operating system requirements before installing.</p></section><p><a href=/services>Services</a> | <a href=/contact>Need help installing</a></p></main>`,
  '/phone': `<main><h1>Shopnoltd Phone</h1><p>Business calling, team communication, and meetings in one place.</p><section><h2>What it is for</h2><ul><li>Voice calls for teams and customers</li><li>Online meetings</li><li>Team communication connected to your Shopnoltd workspace</li></ul></section><p><a href=/pricing>Plans</a> | <a href=/services>Other services</a> | <a href=/contact>Contact</a></p></main>`,
  '/domain-registration': `<main><h1>Domain Registration</h1><p>Search for an available Shopnoltd subdomain and register your online address.</p><section><h2>How it works</h2><ol><li>Enter the name you want and check whether it is available.</li><li>Create or sign in to your account.</li><li>Register the address and manage it from your account.</li></ol></section><section><h2>Good to know</h2><p>Availability and rules are shown at the time of registration. Review the details before confirming.</p></section><p><a href=/pricing>Pricing</a> | <a href=/services>Services</a> | <a href=/contact>Help with registration</a></p></main>`,
  '/affiliate': `<main><h1>Shopnoltd Affiliate and Tools</h1><p>Information and resources for partners who want to share Shopnoltd with others.</p><section><h2>What you will find</h2><ul><li>Partner information and program details</li><li>Tools and resources for promoting Shopnoltd</li></ul><p>Program terms and availability are shown on this page. Contact us if you have questions before joining.</p></section><p><a href=/services>Services</a> | <a href=/pricing>Pricing</a> | <a href=/contact>Contact</a></p></main>`,
  '/login': `<main id="shopnoltd-login-fallback" role="main" aria-labelledby="login-title" style="max-width:560px;margin:6vh auto;padding:28px 22px;font-family:Arial,Helvetica,sans-serif;color:#0f172a;line-height:1.55"><h1 id="login-title">Sign in to Shopnoltd</h1><p>Secure account sign-in is available here. This page is designed to remain visible even when this browser cannot run the Shopnoltd application.</p><section role="status" aria-live="polite" style="margin:22px 0;padding:18px;border:1px solid #f59e0b;border-radius:10px;background:#fffbeb"><h2 style="margin-top:0">Browser compatibility check</h2><p>If the secure sign-in button does not appear, this browser may not support the required security features. Do not enter your password into an unofficial form.</p><p>Open <strong>https://shopnoltd.dpdns.org/login</strong> in an up-to-date browser on a phone or computer, complete sign-in there, and retry on this device.</p></section><p><a href="/login" style="display:inline-block;padding:12px 18px;background:#0284c7;color:white;border-radius:8px;text-decoration:none">Retry secure sign-in</a></p><p><a href="/">Return to Shopnoltd home</a></p><noscript><p role="alert">JavaScript is disabled. Secure sign-in requires JavaScript; enable it or use a supported browser on another device.</p></noscript></main>`,
  '/callback': `<main id="shopnoltd-callback-fallback" role="main" aria-labelledby="callback-title" style="max-width:560px;margin:6vh auto;padding:28px 22px;font-family:Arial,Helvetica,sans-serif;color:#0f172a;line-height:1.55"><h1 id="callback-title">Completing secure sign-in</h1><p>Shopnoltd is returning from the identity provider. Keep this page open while sign-in completes.</p><section role="status" aria-live="polite" style="margin:22px 0;padding:18px;border:1px solid #f59e0b;border-radius:10px;background:#fffbeb"><h2 style="margin-top:0">Sign-in has not completed</h2><p>If this message remains visible, this browser may not support the secure sign-in flow or its session storage. Return to the login page and retry using an up-to-date browser. Do not copy or share the address bar while it contains sign-in parameters.</p></section><p><a href="/login">Return to secure login</a></p></main>`,
}

function escapeHtml(value) {
  return value.replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}

function pageHtml(path, title, description) {
  const canonical = 'https://shopnoltd.dpdns.org' + (path === '/' ? '/' : path + '/')
  let html = baseHtml
  html = html.replace(/<title>[\s\S]*?<\/title>/i, '<title>' + escapeHtml(title) + '</title>')
  html = html.replace(/<meta\s+name="description"[\s\S]*?\/>/i, '<meta name="description" content="' + escapeHtml(description) + '" />')
  html = html.replace(/<link\s+rel="canonical"[^>]*\/>/i, '<link rel="canonical" href="' + canonical + '" />')
  html = html.replace(/<meta\s+property="og:url"[^>]*\/>/i, '<meta property="og:url" content="' + canonical + '" />')
  html = html.replace(/<meta\s+property="og:title"[^>]*\/>/i, '<meta property="og:title" content="' + escapeHtml(title) + '" />')
  html = html.replace(/<meta\s+property="og:description"[^>]*\/>/i, '<meta property="og:description" content="' + escapeHtml(description) + '" />')
  const body = staticBodies[path] || '<main><h1>' + escapeHtml(title) + '</h1><p>' + escapeHtml(description) + '</p><p><a href="/services">Explore Shopnoltd services</a> · <a href="/contact">Contact Shopnoltd</a></p></main>'
  html = html.replace('<div id="root"></div>', '<div id="root">' + body + '</div>')
  return html
}

for (const [path, [title, description]] of Object.entries(pages)) {
  const relativePath = path === '/' ? 'index.html' : path.slice(1) + '/index.html'
  const destination = resolve(outputDirectory, relativePath)
  await mkdir(dirname(destination), { recursive: true })
  await writeFile(destination, pageHtml(path, title, description), 'utf8')
}

console.log('Generated route-specific SEO HTML and crawlable body content for ' + Object.keys(pages).length + ' public routes.')
