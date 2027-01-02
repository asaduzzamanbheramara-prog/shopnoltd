import { useEffect, useState } from 'react'
const STORAGE_KEY = 'shopno_locale'
const CHANGE_EVENT = 'shopno:locale-change'
export const SUPPORTED_LOCALES = Object.freeze([{ code: 'en', label: 'English' }, { code: 'bn', label: 'বাংলা' }])
const translations = { bn: {
'About':'পরিচিতি','AI':'এআই','Affiliate & Tools':'অ্যাফিলিয়েট ও টুলস','Advertise':'বিজ্ঞাপন','Android Cloud':'অ্যান্ড্রয়েড ক্লাউড','Automation':'অটোমেশন','Blog':'ব্লগ','Connect Device':'ডিভাইস সংযোগ','Contact':'যোগাযোগ','Create Website':'ওয়েবসাইট তৈরি','Discover':'আবিষ্কার','Domains':'ডোমেইন','Downloads':'ডাউনলোড','Feed':'ফিড','Interior':'ইন্টেরিয়র','Offers':'অফার','Phone':'ফোন','Pricing':'মূল্য','Profiles':'প্রোফাইল','Services':'সেবাসমূহ','VPN':'ভিপিএন','Work':'কাজ','Language':'ভাষা','Main navigation':'প্রধান নেভিগেশন','Install Shopnoltd':'Shopnoltd ইনস্টল করুন','Menu':'মেনু','Close':'বন্ধ','Login':'লগইন','Register':'নিবন্ধন','Dashboard':'ড্যাশবোর্ড','Platform Accounts':'প্ল্যাটফর্ম অ্যাকাউন্ট','Platform Directory':'প্ল্যাটফর্ম তালিকা','Create Work':'কাজ তৈরি','My Created Work':'আমার তৈরি কাজ','Refer & Earn':'রেফার করুন ও আয় করুন','Wallet':'ওয়ালেট','Transactions':'লেনদেন','Exchange':'এক্সচেঞ্জ','Notifications':'নোটিফিকেশন','Account':'অ্যাকাউন্ট','My Domains':'আমার ডোমেইন','My Active Works':'আমার চলমান কাজ','My Submission':'আমার জমা','Work Review':'কাজ পর্যালোচনা','My Blog':'আমার ব্লগ','Admin':'অ্যাডমিন','Authorized Devices':'অনুমোদিত ডিভাইস','Analytics':'অ্যানালিটিক্স','Advertising Control':'বিজ্ঞাপন নিয়ন্ত্রণ','Payment Accounts':'পেমেন্ট অ্যাকাউন্ট','Database':'ডেটাবেস','Task Rates':'কাজের রেট','Work Marketplace':'কাজের মার্কেটপ্লেস','Referral Rewards':'রেফারেল পুরস্কার','Infrastructure':'ইনফ্রাস্ট্রাকচার','Profile Videos':'প্রোফাইল ভিডিও','Service Orders':'সেবা অর্ডার','Logout':'লগআউট','Shopnoltd Services':'Shopnoltd সেবাসমূহ','Business Applications':'ব্যবসায়িক অ্যাপ্লিকেশন','Connected Platforms':'সংযুক্ত প্ল্যাটফর্ম','Administration':'প্রশাসন','All':'সব','Search services, tools or integrations…':'সেবা, টুল বা ইন্টিগ্রেশন খুঁজুন…','Search services':'সেবা খুঁজুন','Filter by category':'ক্যাটাগরি অনুযায়ী বাছাই','Open administration':'প্রশাসন খুলুন','Create application':'অ্যাপ্লিকেশন তৈরি','Configure integration':'ইন্টিগ্রেশন কনফিগার','Open workspace':'ওয়ার্কস্পেস খুলুন','Open service':'সেবা খুলুন',
'Core services':'মূল সেবাসমূহ','Cloud devices':'ক্লাউড ডিভাইস','Software & Operating System Installation':'সফটওয়্যার ও অপারেটিং সিস্টেম ইনস্টলেশন',
'Business applications':'ব্যবসায়িক অ্যাপ্লিকেশন','Connected platforms':'সংযুক্ত প্ল্যাটফর্ম','View all':'সব দেখুন',
'One service directory for your workspace, business tools, developer tools, communications, business application builders and supported integrations.':'আপনার ওয়ার্কস্পেস, ব্যবসায়িক টুল, ডেভেলপার টুল, যোগাযোগ, ব্যবসায়িক অ্যাপ্লিকেশন এবং সমর্থিত ইন্টিগ্রেশনের জন্য একক সেবা তালিকা।',
'Start with services managed inside your Shopnoltd workspace, including messaging, calls, notifications and live media.':'মেসেজিং, কল, নোটিফিকেশন এবং লাইভ মিডিয়াসহ Shopnoltd ওয়ার্কস্পেসের সেবাগুলো দিয়ে শুরু করুন।',
'Launch browser-accessible Shopnoltd device workspaces.':'ব্রাউজার থেকে ব্যবহারযোগ্য Shopnoltd ডিভাইস ওয়ার্কস্পেস চালু করুন।',
'Install the official Shopnoltd applications on Windows, Linux, macOS or Android.':'Windows, Linux, macOS অথবা Android-এ Shopnoltd-এর অফিসিয়াল অ্যাপ ইনস্টল করুন।',
'Online software and driver resources, supported OS installation guidance, and offline USB recovery preparation for compatible devices. Actual installation is performed with the device owner\'s approval using official vendor tools.':'অনলাইন সফটওয়্যার ও ড্রাইভার, সমর্থিত OS ইনস্টলেশন নির্দেশিকা এবং সামঞ্জস্যপূর্ণ ডিভাইসের জন্য অফলাইন USB recovery প্রস্তুতি। প্রকৃত ইনস্টলেশন ডিভাইস মালিকের অনুমোদনে অফিসিয়াল vendor tools দিয়ে করা হয়।',
'Create HR, POS, POS Billing System or ERP applications through the existing website and domain workflow.':'বিদ্যমান ওয়েবসাইট ও ডোমেইন workflow দিয়ে HR, POS, POS Billing System অথবা ERP অ্যাপ্লিকেশন তৈরি করুন।',
'Connect supported external platforms through authorized integrations. External availability depends on the provider/API connection.':'অনুমোদিত ইন্টিগ্রেশনের মাধ্যমে সমর্থিত বাহ্যিক প্ল্যাটফর্ম সংযুক্ত করুন। বাহ্যিক সেবা provider/API সংযোগের ওপর নির্ভরশীল।',
'Privileged controls for authorized platform administrators.':'অনুমোদিত platform administrator-দের জন্য বিশেষ নিয়ন্ত্রণ।',
'ABOUT SHOPNOLTD':'SHOPNOLTD সম্পর্কে','Shopnoltd is designed to bring useful online services, professional profiles, marketplace activity, business tools, communication, and digital infrastructure into a single website. The goal is straightforward: make commonly used services easier to discover, understand, and use without hiding important conditions behind a login.':'Shopnoltd এমনভাবে তৈরি করা হয়েছে যাতে প্রয়োজনীয় অনলাইন সেবা, পেশাগত প্রোফাইল, মার্কেটপ্লেসের কার্যক্রম, ব্যবসায়িক সরঞ্জাম, যোগাযোগ এবং ডিজিটাল অবকাঠামো একটি ওয়েবসাইটে একত্রে পাওয়া যায়। লক্ষ্যটি সহজ: লগইন না করেই গুরুত্বপূর্ণ শর্ত গোপন না রেখে সাধারণত ব্যবহৃত সেবাগুলো সহজে খুঁজে পাওয়া, বোঝা ও ব্যবহার করা।','A practical digital-services platform for people and businesses.':'ব্যক্তি ও ব্যবসার জন্য একটি ব্যবহারিক ডিজিটাল-সেবা প্ল্যাটফর্ম।',
'Profiles and marketplace':'প্রোফাইল ও মার্কেটপ্লেস','Public profiles, professional services, work and task listings, submissions, ratings, and discovery tools help people present skills and collaborate.':'পাবলিক প্রোফাইল, পেশাদার সেবা, কাজ ও টাস্কের তালিকা, জমা, রেটিং এবং আবিষ্কারের টুল মানুষকে দক্ষতা তুলে ধরতে ও একসঙ্গে কাজ করতে সহায়তা করে।',
'Business and digital services':'ব্যবসা ও ডিজিটাল সেবা','Shopnoltd brings domains, data collection, communications, downloads, business applications, automation, AI, and other digital services into one workspace.':'Shopnoltd ডোমেইন, তথ্য সংগ্রহ, যোগাযোগ, ডাউনলোড, ব্যবসায়িক অ্যাপ্লিকেশন, অটোমেশন, AI এবং অন্যান্য ডিজিটাল সেবাকে একটি ওয়ার্কস্পেসে নিয়ে আসে।',
'Responsible platform operation':'দায়িত্বশীল প্ল্যাটফর্ম পরিচালনা','The platform uses account controls, protected administrative features, privacy controls, service-provider boundaries, and operational monitoring to keep public and authenticated experiences separated.':'পাবলিক ও লগইন-নির্ভর অভিজ্ঞতা আলাদা রাখতে প্ল্যাটফর্মটি অ্যাকাউন্ট নিয়ন্ত্রণ, সুরক্ষিত প্রশাসনিক সুবিধা, গোপনীয়তা নিয়ন্ত্রণ, সেবা-প্রদানকারীর সীমা এবং কার্যক্রম পর্যবেক্ষণ ব্যবহার করে।',
'Explore the public information':'পাবলিক তথ্য দেখুন','Learn about services, pricing, profiles, downloads, articles, privacy, and the rules that apply before creating an account or using authenticated features.':'অ্যাকাউন্ট তৈরি বা লগইন-নির্ভর সুবিধা ব্যবহারের আগে সেবা, মূল্য, প্রোফাইল, ডাউনলোড, নিবন্ধ, গোপনীয়তা এবং প্রযোজ্য নিয়ম সম্পর্কে জানুন।',
'Contact Shopnoltd':'Shopnoltd-এর সঙ্গে যোগাযোগ','For account, privacy, service, or general website questions, use the support request composer below.':'অ্যাকাউন্ট, গোপনীয়তা, সেবা অথবা ওয়েবসাইট-সংক্রান্ত সাধারণ প্রশ্নের জন্য নিচের সহায়তা অনুরোধ ফর্ম ব্যবহার করুন।',
'Compose a support request':'সহায়তা অনুরোধ লিখুন','Name':'নাম','Required. Enter at least 2 characters.':'আবশ্যক। কমপক্ষে ২টি অক্ষর লিখুন।','Reply email':'উত্তরের ইমেইল','Required. Use an email address where we can reply.':'আবশ্যক। যে ইমেইলে উত্তর দেওয়া যাবে সেটি লিখুন।','Message':'বার্তা','Required. 10–5,000 characters. Do not include passwords or payment secrets.':'আবশ্যক। ১০–৫,০০০ অক্ষর। পাসওয়ার্ড বা পেমেন্টের গোপন তথ্য দেবেন না।','Your full name':'আপনার পূর্ণ নাম','How can we help? (at least 10 characters)':'কীভাবে সহায়তা করতে পারি? (কমপক্ষে ১০ অক্ষর)','Open email draft':'ইমেইল খসড়া খুলুন','Email support':'ইমেইলে সহায়তা','Useful pages':'প্রয়োজনীয় পৃষ্ঠা',
'Sign in to Shopnoltd':'Shopnoltd-এ সাইন ইন করুন','Choose how you want to sign in.':'আপনি কীভাবে সাইন ইন করতে চান তা বেছে নিন।','Unable to start secure sign-in. Please try again.':'নিরাপদ সাইন-ইন শুরু করা যায়নি। আবার চেষ্টা করুন।','Continue with Shopnoltd':'Shopnoltd দিয়ে চালিয়ে যান','OR':'অথবা','Forgot Password?':'পাসওয়ার্ড ভুলে গেছেন?','New to Shopnoltd?':'Shopnoltd-এ নতুন?','Create an account':'অ্যাকাউন্ট তৈরি করুন',
'Create your Shopnoltd account':'আপনার Shopnoltd অ্যাকাউন্ট তৈরি করুন','Create an account with Shopnoltd':'Shopnoltd-এ একটি অ্যাকাউন্ট তৈরি করুন','Register with Shopnoltd':'Shopnoltd-এ নিবন্ধন করুন','OR CONTINUE WITH':'অথবা এটির মাধ্যমে চালিয়ে যান','Already have an account?':'ইতোমধ্যে অ্যাকাউন্ট আছে?','Sign in':'সাইন ইন','By creating an account, you agree to Shopnoltd\'s':'অ্যাকাউন্ট তৈরি করলে আপনি Shopnoltd-এর','Terms':'শর্তাবলি','About Shopnoltd':'Shopnoltd সম্পর্কে','Your email application should open with the support request ready to review. Send it to contact Shopnoltd.':'আপনার ইমেইল অ্যাপ্লিকেশনে পর্যালোচনার জন্য সহায়তা অনুরোধটি খোলার কথা। Shopnoltd-কে পাঠিয়ে দিন।',
'Platform':'প্ল্যাটফর্ম','Business':'ব্যবসা','Productivity':'উৎপাদনশীলতা','Communication':'যোগাযোগ','Social':'সামাজিক','Downloads':'ডাউনলোড','Software & OS':'সফটওয়্যার ও OS','Cloud Devices':'ক্লাউড ডিভাইস','Developer':'ডেভেলপার','Automation':'অটোমেশন','Remote Access':'রিমোট অ্যাক্সেস','Admin':'অ্যাডমিন','Business Apps':'ব্যবসায়িক অ্যাপ','Connected':'সংযুক্ত','Social & Messaging':'সামাজিক মাধ্যম ও মেসেজিং','Video & Social':'ভিডিও ও সামাজিক মাধ্যম','Administration':'প্রশাসন','Visualization':'ভিজ্যুয়ালাইজেশন','Finance':'অর্থব্যবস্থা','Infrastructure':'ইনফ্রাস্ট্রাকচার','Business app':'ব্যবসায়িক অ্যাপ','Shopnoltd':'Shopnoltd','Integration':'ইন্টিগ্রেশন','External service':'বাহ্যিক সেবা',
'Domain Registration':'ডোমেইন নিবন্ধন','Interior Design & Decoration':'ইন্টেরিয়র ডিজাইন ও ডেকোরেশন','ShopnoltdToolbox':'Shopnoltd Toolbox','Messaging & Support':'মেসেজিং ও সহায়তা','Shopnoltd Phone':'Shopnoltd ফোন','Notifications':'নোটিফিকেশন','Social Feed':'সামাজিক ফিড','Cloud Storage':'ক্লাউড স্টোরেজ','Mail':'মেইল','Billing & Subscriptions':'বিলিং ও সাবস্ক্রিপশন','Payments & Wallet':'পেমেন্ট ও ওয়ালেট','Exchange':'এক্সচেঞ্জ','AI Workspace':'AI ওয়ার্কস্পেস','Software & OS Services Center':'সফটওয়্যার ও OS সেবা কেন্দ্র','Android Cloud':'Android Cloud','Code Server':'কোড সার্ভার','API':'API','User Dashboard':'ইউজার ড্যাশবোর্ড','Automation':'অটোমেশন','Forms & Enketo':'ফর্ম ও Enketo','Chatwoot':'Chatwoot','Remote Access':'রিমোট অ্যাক্সেস','Shopnoltd VPN':'Shopnoltd VPN','Webmail':'ওয়েবমেইল','Admin Portal':'অ্যাডমিন পোর্টাল','Device Console':'ডিভাইস কনসোল','HR':'HR','POS':'POS','POS Billing System':'POS বিলিং সিস্টেম','ERP':'ERP','Web & Websites':'ওয়েব ও ওয়েবসাইট','Profiles & Accounts':'প্রোফাইল ও অ্যাকাউন্ট','Email & Notifications':'ইমেইল ও নোটিফিকেশন','WhatsApp':'WhatsApp','Telegram':'Telegram','Messenger':'Messenger','Instagram':'Instagram','Facebook':'Facebook','LinkedIn':'LinkedIn','X':'X','TikTok':'TikTok','YouTube':'YouTube','Automation Hub':'অটোমেশন হাব',
'One service directory for your workspace, business tools, developer tools, communications, business application builders and supported integrations.':'আপনার ওয়ার্কস্পেস, ব্যবসায়িক টুল, ডেভেলপার টুল, যোগাযোগ, ব্যবসায়িক অ্যাপ্লিকেশন এবং সমর্থিত ইন্টিগ্রেশনের জন্য একক সেবা তালিকা.',
'Core services available through the Shopnoltd workspace.':'Shopnoltd ওয়ার্কস্পেসের মাধ্যমে পাওয়া মূল সেবাসমূহ।','HR, POS, POS Billing System and ERP are first-class website-builder targets. Creating one carries the selected type into the existing domain/site workflow.':'HR, POS, POS Billing System এবং ERP ওয়েবসাইট নির্মাতার প্রধান অ্যাপ্লিকেশন লক্ষ্য। একটি তৈরি করলে নির্বাচিত ধরনটি বিদ্যমান ডোমেইন/সাইট workflow-তে যুক্ত হয়।','External platforms and integration workflows. Availability depends on the authorized provider/API connection.':'বাহ্যিক প্ল্যাটফর্ম ও ইন্টিগ্রেশন workflow। প্রাপ্যতা অনুমোদিত provider/API সংযোগের ওপর নির্ভর করে।','Privileged administration surfaces for authorized platform administrators.':'অনুমোদিত platform administrator-দের জন্য বিশেষ প্রশাসনিক সুবিধা।','Services and connected platforms shown':'দেখানো সেবা ও সংযুক্ত প্ল্যাটফর্ম','No matching service. Try another search or category.':'মিল পাওয়া যায়নি। অন্য শব্দ বা ক্যাটাগরি দিয়ে খুঁজুন।','Privacy Policy':'গোপনীয়তা নীতি',
'Explore public Shopnoltd activity, useful work and new opportunities.':'Shopnoltd-এর পাবলিক কার্যক্রম, প্রয়োজনীয় কাজ এবং নতুন সুযোগ খুঁজে দেখুন।','Loading discovery…':'আবিষ্কারের তথ্য লোড হচ্ছে…','Community':'কমিউনিটি','Open Feed':'ফিড খুলুন','No public posts yet.':'এখনো কোনো পাবলিক পোস্ট নেই।','Open post':'পোস্ট খুলুন','Open work':'কাজ খুলুন','Browse all work':'সব কাজ দেখুন','No open work is currently available.':'এই মুহূর্তে কোনো খোলা কাজ নেই।','No deadline':'শেষ সময় নির্ধারিত নয়',
'Product updates, platform guides and service news from Shopnoltd.':'Shopnoltd-এর পণ্য আপডেট, প্ল্যাটফর্ম নির্দেশিকা এবং সেবা সংবাদ।','Saved articles':'সংরক্ষিত নিবন্ধ','Open unified Feed':'সমন্বিত ফিড খুলুন','Search articles…':'নিবন্ধ খুঁজুন…','Retry':'আবার চেষ্টা করুন','Loading published articles…':'প্রকাশিত নিবন্ধ লোড হচ্ছে…','The blog could not be loaded.':'ব্লগ লোড করা যায়নি।','No published articles match your search.':'আপনার অনুসন্ধানের সঙ্গে মেলে এমন প্রকাশিত নিবন্ধ নেই।',
'Shopnoltd Profiles':'Shopnoltd প্রোফাইল','Explore Shopnoltd\'s office profiles and public professional profiles published by members. Each profile has its own shareable link and may include portfolio videos.':'Shopnoltd-এর অফিস প্রোফাইল এবং সদস্যদের প্রকাশিত পাবলিক পেশাদার প্রোফাইল দেখুন। প্রতিটি প্রোফাইলের নিজস্ব শেয়ারযোগ্য লিংক রয়েছে এবং এতে পোর্টফোলিও ভিডিও থাকতে পারে।','Community professional profiles':'কমিউনিটির পেশাদার প্রোফাইল','Members choose what to publish. Private profiles are never listed here; public profiles can be opened and shared across phones, tablets and computers.':'সদস্যরা নিজেরাই কী প্রকাশ করবেন তা বেছে নেন। ব্যক্তিগত প্রোফাইল এখানে দেখানো হয় না; পাবলিক প্রোফাইল ফোন, ট্যাবলেট ও কম্পিউটারে খোলা ও শেয়ার করা যায়।','Loading published member profiles…':'প্রকাশিত সদস্য প্রোফাইল লোড হচ্ছে…','No member profiles have been published yet.':'এখনো কোনো সদস্য প্রোফাইল প্রকাশিত হয়নি।','Open profile':'প্রোফাইল খুলুন','Download PDF':'PDF ডাউনলোড','Scan to open this profile':'এই প্রোফাইল খুলতে স্ক্যান করুন','View profile & videos':'প্রোফাইল ও ভিডিও দেখুন',
'or use an enabled social provider.':'অথবা সক্রিয় সামাজিক মাধ্যম ব্যবহার করুন।','Continue with Google':'Google দিয়ে চালিয়ে যান','Continue with Facebook':'Facebook দিয়ে চালিয়ে যান','Continue with GitHub':'GitHub দিয়ে চালিয়ে যান','Sign up with Google':'Google দিয়ে নিবন্ধন করুন','Sign up with Facebook':'Facebook দিয়ে নিবন্ধন করুন','Sign up with GitHub':'GitHub দিয়ে নিবন্ধন করুন','Share':'শেয়ার করুন','QR code for':'এর QR কোড','and':'এবং',
'Free':'ফ্রি','Starter':'স্টার্টার','Pro':'প্রো','Business':'ব্যবসা','Enterprise':'এন্টারপ্রাইজ','1 user':'১ জন ব্যবহারকারী','1 GB storage':'১ GB স্টোরেজ','Community support':'কমিউনিটি সহায়তা','5 users':'৫ জন ব্যবহারকারী','50 GB storage':'৫০ GB স্টোরেজ','Email support':'ইমেইল সহায়তা','25 users':'২৫ জন ব্যবহারকারী','500 GB storage':'৫০০ GB স্টোরেজ','Priority support':'অগ্রাধিকারভিত্তিক সহায়তা','100 users':'১০০ জন ব্যবহারকারী','5 TB storage':'৫ TB স্টোরেজ','24/7 support':'২৪/৭ সহায়তা','Unlimited users':'সীমাহীন ব্যবহারকারী','Unlimited storage':'সীমাহীন স্টোরেজ','Dedicated success manager':'নির্দিষ্ট গ্রাহক-সাফল্য ব্যবস্থাপক','Choose':'নির্বাচন করুন','/mo':'/মাস','Privacy':'গোপনীয়তা','Terms of Service':'সেবার শর্তাবলি','Contact':'যোগাযোগ','Services':'সেবাসমূহ','Profiles':'প্রোফাইল','Blog':'ব্লগ','Terms':'শর্তাবলি',
'Download':'ডাউনলোড','Shopnoltd Downloads':'Shopnoltd ডাউনলোড','Official Shopnoltd installers and native applications. Release assets are published from GitHub Actions so the website does not depend on files stored on the local server.':'Shopnoltd-এর অফিসিয়াল ইনস্টলার ও নেটিভ অ্যাপ্লিকেশন। ওয়েবসাইট যেন স্থানীয় সার্ভারে রাখা ফাইলের ওপর নির্ভর না করে, সে জন্য GitHub Actions থেকে রিলিজ ফাইল প্রকাশ করা হয়।',
'Windows, Linux & macOS':'Windows, Linux ও macOS','Shopnoltd desktop shell installers for the live Shopnoltd workspace.':'সক্রিয় Shopnoltd ওয়ার্কস্পেসের জন্য ডেস্কটপ অ্যাপ ইনস্টলার।','View desktop release':'ডেস্কটপ রিলিজ দেখুন','Shopnoltd, Shopnoltd Admin and ShopnoltdCollect native Android applications.':'Shopnoltd, Shopnoltd Admin এবং ShopnoltdCollect-এর নেটিভ Android অ্যাপ্লিকেশন।','Open Android Cloud':'Android Cloud খুলুন','Install on your device':'আপনার ডিভাইসে ইনস্টল করুন','Android phone or tablet':'Android ফোন বা ট্যাবলেট','Choose Shopnoltd or Shopnoltd Admin above and download the APK.':'উপর থেকে Shopnoltd অথবা Shopnoltd Admin বেছে নিয়ে APK ডাউনলোড করুন।','Open the downloaded APK from your device\'s Downloads folder.':'আপনার ডিভাইসের Downloads ফোল্ডার থেকে ডাউনলোড করা APK খুলুন।','If Android asks, allow this browser or file manager to install unknown apps for this installation.':'Android অনুমতি চাইলে এই ইনস্টলেশনের জন্য ব্রাউজার বা ফাইল ম্যানেজারকে unknown apps ইনস্টল করার অনুমতি দিন।','Review the app name and requested permissions, then tap Install.':'অ্যাপের নাম ও চাওয়া অনুমতিগুলো যাচাই করে Install চাপুন।','After installation, turn off the browser/file manager\'s unknown-app install permission again.':'ইনস্টল শেষে ব্রাউজার/ফাইল ম্যানেজারের unknown-app ইনস্টল অনুমতি আবার বন্ধ করুন।','These are QA/debug builds, not production Play Store releases. Install only if you trust this test build. Do not bypass Android security warnings.':'এগুলো QA/debug build, production Play Store release নয়। পরীক্ষামূলক build-টি বিশ্বাসযোগ্য হলেই ইনস্টল করুন। Android-এর নিরাপত্তা সতর্কতা এড়িয়ে যাবেন না।','Windows, Linux or macOS':'Windows, Linux অথবা macOS','Download the matching installer above and open it on that computer. Windows may ask you to confirm the installer; macOS builds may be unsigned/not notarized, so do not bypass system protections unless you have independently verified and trust the build.':'উপরের তালিকা থেকে উপযুক্ত ইনস্টলার ডাউনলোড করে সংশ্লিষ্ট কম্পিউটারে খুলুন। Windows ইনস্টলার নিশ্চিত করতে বলতে পারে; macOS build স্বাক্ষরিত/notarized নাও হতে পারে। নিজে যাচাই করে build-টি বিশ্বাস না করলে সিস্টেম সুরক্ষা এড়িয়ে যাবেন না।','iPhone or iPad':'iPhone অথবা iPad','A signed public iOS/iPadOS installer is not currently available. Use the Shopnoltd website in Safari; no IPA sideload option is advertised.':'স্বাক্ষরিত পাবলিক iOS/iPadOS ইনস্টলার এখনো পাওয়া যাচ্ছে না। Safari-তে Shopnoltd ওয়েবসাইট ব্যবহার করুন; IPA sideload-এর কোনো বিকল্প প্রকাশ করা হয়নি।','Use Android without installing on your physical phone':'নিজের ফোনে ইনস্টল না করেই Android ব্যবহার করুন','Launch Android Cloud':'Android Cloud চালু করুন','Open Android Cloud to start a private browser-based Android emulator. Sign in, launch the device, then install an official Shopnoltd app or upload another APK inside that emulator. This is a separate cloud device, not remote installation onto your phone.':'ব্যক্তিগত browser-based Android emulator চালু করতে Android Cloud খুলুন। সাইন ইন করে ডিভাইস চালু করুন, এরপর emulator-এর ভেতরে Shopnoltd-এর অফিসিয়াল অ্যাপ ইনস্টল করুন অথবা অন্য APK আপলোড করুন। এটি আলাদা cloud device; আপনার ফোনে remote installation নয়।','Integrity and release status':'ফাইলের অখণ্ডতা ও রিলিজের অবস্থা',"Shopnoltd AI Operator":"Shopnoltd AI অপারেটর","Shopnoltd · Control Center":"Shopnoltd · নিয়ন্ত্রণ কেন্দ্র","Unified Operator Workspaces":"সমন্বিত অপারেটর ওয়ার্কস্পেস","Unified interface · connector-dependent execution":"সমন্বিত ইন্টারফেস · সংযোগকারীর ওপর নির্ভরশীল কার্যক্রম","Website AI":"ওয়েবসাইট AI","Computer AI":"কম্পিউটার AI","Cloud AI":"ক্লাউড AI","Developer AI":"ডেভেলপার AI","Shopnoltd Computer Workspace":"Shopnoltd কম্পিউটার ওয়ার্কস্পেস","Live read-only diagnostics":"লাইভ read-only ডায়াগনস্টিক","This browser · compatibility check":"এই ব্রাউজার · সামঞ্জস্য পরীক্ষা","Browser":"ব্রাউজার","Platform":"প্ল্যাটফর্ম","Language":"ভাষা","Screen":"স্ক্রিন","Available":"উপলভ্য","Unavailable":"অনুপলভ্য","Secure context (HTTPS)":"নিরাপদ সংযোগ (HTTPS)","Service Worker":"সার্ভিস ওয়ার্কার","Clipboard API (permission required)":"ক্লিপবোর্ড API (অনুমতি প্রয়োজন)","Touch input":"টাচ ইনপুট","Device":"ডিভাইস","Read-only operation":"শুধু-পঠন অপারেশন","System information":"সিস্টেমের তথ্য","Disk usage":"ডিস্ক ব্যবহার","Memory usage":"মেমোরি ব্যবহার","Shopnoltd health checks":"Shopnoltd স্বাস্থ্য পরীক্ষা","Remote-device health":"রিমোট ডিভাইসের স্বাস্থ্য","Windows + Ubuntu host resource audit (read-only)":"Windows + Ubuntu হোস্ট রিসোর্স অডিট (শুধু-পঠন)","Run diagnostic":"ডায়াগনস্টিক চালান","Running…":"চলছে…","Refresh devices":"ডিভাইস রিফ্রেশ","Previous Shopnoltd tasks":"Shopnoltd-এর পূর্ববর্তী কাজ","Browse provider catalogue →":"প্রোভাইডার তালিকা দেখুন →","Auto Country":"স্বয়ংক্রিয় দেশ","Auto IP":"স্বয়ংক্রিয় IP","Auto Devices":"স্বয়ংক্রিয় ডিভাইস","Auto Browser":"স্বয়ংক্রিয় ব্রাউজার","AI & Agent Workspace":"AI ও এজেন্ট ওয়ার্কস্পেস","Platform Directory":"প্ল্যাটফর্ম তালিকা","Connected Accounts":"সংযুক্ত অ্যাকাউন্ট","Work & Task Marketplace":"কাজ ও টাস্ক মার্কেটপ্লেস","Social & Blog":"সামাজিক মাধ্যম ও ব্লগ","Advertising":"বিজ্ঞাপন","Affiliate & Offers":"অ্যাফিলিয়েট ও অফার","Domains & Websites":"ডোমেইন ও ওয়েবসাইট","Email & Communications":"ইমেইল ও যোগাযোগ","Payments & Orders":"পেমেন্ট ও অর্ডার","OS, Software & USB":"OS, সফটওয়্যার ও USB","Cloud & Developer Tools":"ক্লাউড ও ডেভেলপার টুল","Workflow Integrations":"ওয়ার্কফ্লো ইন্টিগ্রেশন","Terminal":"টার্মিনাল","Files":"ফাইল","Processes":"প্রসেস","Live Desktop":"লাইভ ডেস্কটপ","Command sessions":"কমান্ড সেশন","Browse and transfer":"ব্রাউজ ও স্থানান্তর","Inspect and manage":"পরিদর্শন ও ব্যবস্থাপনা","Screen, mouse and keyboard":"স্ক্রিন, মাউস ও কিবোর্ড","Agent/API integration required":"এজেন্ট/API ইন্টিগ্রেশন প্রয়োজন","Browser Session Connector":"ব্রাউজার সেশন সংযোগকারী","Download ZIP":"ZIP ডাউনলোড","Approved Shopnoltd runtime":"অনুমোদিত Shopnoltd রানটাইম","PC-1 · Main host":"PC-1 · প্রধান হোস্ট","Render · Stateless runtime":"Render · স্টেটলেস রানটাইম","Neon · Managed database":"Neon · পরিচালিত ডেটাবেস","Cloudflare + GitHub":"Cloudflare + GitHub"
}}
export function getLocale() {
 if (typeof window === 'undefined') return 'en'
 try {
   const saved=window.localStorage.getItem(STORAGE_KEY)
   if (SUPPORTED_LOCALES.some(item=>item.code===saved)) return saved
   const browserLanguages = navigator.languages || [navigator.language]
   const detected = browserLanguages.map(value => String(value || '').split('-')[0].toLowerCase())
   return SUPPORTED_LOCALES.find(item => detected.includes(item.code))?.code || 'en'
 } catch { return 'en' }
}
export function setLocale(locale) {
 const next=SUPPORTED_LOCALES.some(item=>item.code===locale)?locale:'en'
 if (typeof window !== 'undefined') {
   try { window.localStorage.setItem(STORAGE_KEY,next) } catch {}
   window.dispatchEvent(new Event(CHANGE_EVENT))
   window.dispatchEvent(new Event(CHANGE_PREFERENCES_EVENT))
 }
 return next
}
export function useLocale() {
 const [locale,setCurrentLocale]=useState(getLocale)
 useEffect(()=>{ const update=()=>setCurrentLocale(getLocale()); window.addEventListener(CHANGE_EVENT,update); return ()=>window.removeEventListener(CHANGE_EVENT,update) },[])
 return locale
}
const reverseTranslations = Object.freeze(Object.fromEntries(Object.entries(translations.bn).map(([source, translated]) => [translated, source])))
export function translate(message,locale='en') {
 const value = String(message ?? '')
 if (locale === 'bn') return translations.bn[value] || value
 return reverseTranslations[value] || value
}

// Keep all currently mounted and dynamically-rendered UI copy in sync with the
// selected locale. Only exact, reviewed dictionary entries are translated.
export function observeDocumentTranslations(locale) {
 if (typeof document === 'undefined' || typeof MutationObserver === 'undefined') return () => {}
 const ignored = 'SCRIPT,STYLE,NOSCRIPT,CODE,PRE,TEXTAREA,INPUT'
 const translateText = node => {
   const raw = node.nodeValue || ''
   const match = raw.match(/^(\s*)([\s\S]*?)(\s*)$/)
   if (!match || !match[2]) return
   const next = match[1] + translate(match[2], locale) + match[3]
   if (next !== raw) node.nodeValue = next
 }
 const translateAttributes = element => {
   if (!(element instanceof Element) || element.closest(ignored)) return
   for (const name of ['aria-label', 'title', 'placeholder']) {
     const value = element.getAttribute(name)
     if (value) {
       const next = translate(value, locale)
       if (next !== value) element.setAttribute(name, next)
     }
   }
 }
 const translateElement = element => {
   if (!(element instanceof Element) || element.closest(ignored)) return
   translateAttributes(element)
   element.querySelectorAll('*').forEach(translateAttributes)
   const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT)
   const nodes = []
   while (walker.nextNode()) nodes.push(walker.currentNode)
   nodes.forEach(translateText)
 }
 const apply = () => translateElement(document.documentElement)
 apply()
 const observer = new MutationObserver(records => {
   for (const record of records) {
     if (record.type === 'characterData') translateText(record.target)
     else if (record.type === 'attributes') translateElement(record.target)
     else for (const node of record.addedNodes) {
       if (node.nodeType === Node.TEXT_NODE) translateText(node)
       else if (node.nodeType === Node.ELEMENT_NODE) translateElement(node)
     }
   }
 })
 observer.observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['aria-label', 'title', 'placeholder'] })
 return () => observer.disconnect()
}
export function sortByLocale(items,getLabel=item=>item?.name??'',locale='en') {
 const collator=new Intl.Collator(locale,{sensitivity:'base',numeric:true})
 return [...items].sort((a,b)=>collator.compare(getLabel(a),getLabel(b)))
}

export function formatDateTime(value, locale = getRegionalPreferences().locale, options = {}) {
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const preferences = getRegionalPreferences()
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short', timeZone: preferences.timezone, ...options }).format(date)
}

export function formatNumber(value, locale = getRegionalPreferences().locale, options = {}) {
  const number = Number(value)
  if (!Number.isFinite(number)) return ''
  return new Intl.NumberFormat(locale, options).format(number)
}

export function formatCurrency(value, currency = getRegionalPreferences().currency, locale = getRegionalPreferences().locale, options = {}) {
  const number = Number(value)
  if (!Number.isFinite(number)) return ''
  return new Intl.NumberFormat(locale, { style: 'currency', currency, ...options }).format(number)
}


const COUNTRY_STORAGE_KEY = 'shopno_country'
const TIMEZONE_STORAGE_KEY = 'shopno_timezone'
const CURRENCY_STORAGE_KEY = 'shopno_currency'
const CHANGE_PREFERENCES_EVENT = 'shopno:regional-preferences-change'

// Country-to-currency defaults for major worldwide markets.
const COUNTRY_CURRENCIES = Object.freeze({
US:'USD',CA:'CAD',MX:'MXN',BR:'BRL',AR:'ARS',CL:'CLP',CO:'COP',PE:'PEN',GB:'GBP',IE:'EUR',FR:'EUR',DE:'EUR',ES:'EUR',PT:'EUR',IT:'EUR',NL:'EUR',BE:'EUR',LU:'EUR',AT:'EUR',FI:'EUR',GR:'EUR',CY:'EUR',MT:'EUR',SK:'EUR',SI:'EUR',EE:'EUR',LV:'EUR',LT:'EUR',HR:'EUR',CH:'CHF',NO:'NOK',SE:'SEK',DK:'DKK',IS:'ISK',PL:'PLN',CZ:'CZK',HU:'HUF',RO:'RON',BG:'BGN',RS:'RSD',UA:'UAH',TR:'TRY',RU:'RUB',GE:'GEL',AM:'AMD',AZ:'AZN',
BD:'BDT',IN:'INR',PK:'PKR',LK:'LKR',NP:'NPR',BT:'BTN',MV:'MVR',AF:'AFN',CN:'CNY',HK:'HKD',MO:'MOP',TW:'TWD',JP:'JPY',KR:'KRW',MN:'MNT',SG:'SGD',MY:'MYR',TH:'THB',ID:'IDR',PH:'PHP',VN:'VND',KH:'KHR',LA:'LAK',MM:'MMK',BN:'BND',AU:'AUD',NZ:'NZD',FJ:'FJD',PG:'PGK',WS:'WST',TO:'TOP',VU:'VUV',
AE:'AED',SA:'SAR',QA:'QAR',KW:'KWD',BH:'BHD',OM:'OMR',IL:'ILS',JO:'JOD',LB:'LBP',IQ:'IQD',IR:'IRR',YE:'YER',EG:'EGP',ZA:'ZAR',NG:'NGN',KE:'KES',UG:'UGX',TZ:'TZS',GH:'GHS',ET:'ETB',MA:'MAD',DZ:'DZD',TN:'TND',LY:'LYD',SD:'SDG',RW:'RWF',SN:'XOF',CI:'XOF',BF:'XOF',ML:'XOF',NE:'XOF',TG:'XOF',BJ:'XOF',CM:'XAF',GA:'XAF',CG:'XAF',TD:'XAF',CF:'XAF',GQ:'XAF',ZM:'ZMW',ZW:'ZWG',MW:'MWK',MZ:'MZN',AO:'AOA',BW:'BWP',NA:'NAD',SZ:'SZL',LS:'LSL',MU:'MUR',SC:'SCR',MG:'MGA',KM:'KMF',
CR:'CRC',PA:'PAB',GT:'GTQ',HN:'HNL',SV:'USD',NI:'NIO',BZ:'BZD',DO:'DOP',JM:'JMD',TT:'TTD',BS:'BSD',BB:'BBD',GY:'GYD',SR:'SRD',UY:'UYU',PY:'PYG',BO:'BOB',VE:'VES',EC:'USD',KZ:'KZT',UZ:'UZS',KG:'KGS',TJ:'TJS',TM:'TMT'
})
const COUNTRY_TIMEZONES = Object.freeze({BD:'Asia/Dhaka',IN:'Asia/Kolkata',PK:'Asia/Karachi',NP:'Asia/Kathmandu',LK:'Asia/Colombo',US:'America/New_York',CA:'America/Toronto',GB:'Europe/London',IE:'Europe/Dublin',FR:'Europe/Paris',DE:'Europe/Berlin',ES:'Europe/Madrid',IT:'Europe/Rome',NL:'Europe/Amsterdam',CH:'Europe/Zurich',JP:'Asia/Tokyo',KR:'Asia/Seoul',CN:'Asia/Shanghai',SG:'Asia/Singapore',MY:'Asia/Kuala_Lumpur',TH:'Asia/Bangkok',ID:'Asia/Jakarta',PH:'Asia/Manila',AE:'Asia/Dubai',SA:'Asia/Riyadh',AU:'Australia/Sydney',NZ:'Pacific/Auckland',ZA:'Africa/Johannesburg',NG:'Africa/Lagos',KE:'Africa/Nairobi',EG:'Africa/Cairo',BR:'America/Sao_Paulo',MX:'America/Mexico_City',AR:'America/Argentina/Buenos_Aires'})
const COUNTRY_NAMES = typeof Intl.DisplayNames === 'function' ? new Intl.DisplayNames(['en'], { type: 'region' }) : null
export const SUPPORTED_CURRENCIES = Object.freeze([...new Set(Object.values(COUNTRY_CURRENCIES))].sort())
export const SUPPORTED_TIMEZONES = Object.freeze(['UTC', ...(typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : ['Asia/Dhaka','Asia/Kolkata','Europe/London','Europe/Paris','America/New_York','America/Los_Angeles','Australia/Sydney'])].filter((zone, index, all) => all.indexOf(zone) === index))
export const SUPPORTED_COUNTRIES = Object.freeze(Object.entries(COUNTRY_CURRENCIES)
  .map(([code, currency]) => ({ code, label: COUNTRY_NAMES?.of(code) || code, currency }))
  .sort((a, b) => a.label.localeCompare(b.label)))

function isValidTimeZone(value) {
  if (typeof value !== 'string' || !value) return false
  try { new Intl.DateTimeFormat('en-US', { timeZone: value }); return true } catch { return false }
}
function isValidCurrency(value) {
  if (typeof value !== 'string' || !/^[A-Z]{3}$/.test(value)) return false
  try {
    if (typeof Intl.supportedValuesOf === 'function') return Intl.supportedValuesOf('currency').includes(value)
    new Intl.NumberFormat('en-US', { style: 'currency', currency: value })
    return true
  } catch { return false }
}
function browserTimezone() {
  try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'America/New_York' } catch { return 'America/New_York' }
}
function browserRegion() {
  try {
    const languages = typeof navigator !== 'undefined' ? (navigator.languages || [navigator.language]) : ['en-US']
    for (const language of languages.filter(Boolean)) {
      const region = new Intl.Locale(language).maximize().region
      if (region && COUNTRY_CURRENCIES[region]) return region
    }
  } catch {}
  return null
}
function countryFromTimezone(zone) {
  const city = String(zone || '').split('/').slice(-1)[0]
  const byCity = {
    Dhaka:'BD',Kolkata:'IN',Calcutta:'IN',Karachi:'PK',Kathmandu:'NP',Colombo:'LK',Tokyo:'JP',Seoul:'KR',Shanghai:'CN',Singapore:'SG',Dubai:'AE',Riyadh:'SA',Bangkok:'TH',Jakarta:'ID',Manila:'PH',Hong_Kong:'HK',Taipei:'TW',
    London:'GB',Dublin:'IE',Paris:'FR',Berlin:'DE',Madrid:'ES',Rome:'IT',Amsterdam:'NL',Zurich:'CH',Oslo:'NO',Stockholm:'SE',Copenhagen:'DK',Warsaw:'PL',Istanbul:'TR',Moscow:'RU',
    Sydney:'AU',Melbourne:'AU',Perth:'AU',Brisbane:'AU',Adelaide:'AU',Toronto:'CA',Vancouver:'CA',Montreal:'CA',Mexico_City:'MX',Sao_Paulo:'BR',Buenos_Aires:'AR',New_York:'US',Chicago:'US',Denver:'US',Los_Angeles:'US',
    Johannesburg:'ZA',Lagos:'NG',Nairobi:'KE',Cairo:'EG',Casablanca:'MA'
  }
  return byCity[city] || null
}
// Shopnoltd is a worldwide platform. US / USD / English / Eastern Time are
// neutral initial display defaults; each visitor can choose local preferences.
export const DEFAULT_REGIONAL_PREFERENCES = Object.freeze({
  country: 'US',
  timezone: 'America/New_York',
  currency: 'USD',
  locale: 'en-US',
})
export function getRegionalPreferences() {
  if (typeof window === 'undefined') return DEFAULT_REGIONAL_PREFERENCES
  try {
    const storedCountry = window.localStorage.getItem(COUNTRY_STORAGE_KEY)
    const country = COUNTRY_CURRENCIES[storedCountry] ? storedCountry : DEFAULT_REGIONAL_PREFERENCES.country
    const storedTimezone = window.localStorage.getItem(TIMEZONE_STORAGE_KEY)
    const storedCurrency = window.localStorage.getItem(CURRENCY_STORAGE_KEY)
    const language = getLocale()
    return {
      country,
      timezone: isValidTimeZone(storedTimezone) ? storedTimezone : DEFAULT_REGIONAL_PREFERENCES.timezone,
      currency: isValidCurrency(storedCurrency) ? storedCurrency : COUNTRY_CURRENCIES[country] || 'USD',
      locale: language === 'bn' ? 'bn-BD' : `en-${country}`,
    }
  } catch { return DEFAULT_REGIONAL_PREFERENCES }
}
export function setRegionalPreferences({ country, timezone, currency, manualTimezone = false } = {}) {
  const current = getRegionalPreferences()
  const nextCountry = COUNTRY_CURRENCIES[country] ? country : current.country
  const countryChanged = nextCountry !== current.country
  const next = {
    country: nextCountry,
    timezone: isValidTimeZone(timezone) ? timezone : (countryChanged ? (COUNTRY_TIMEZONES[nextCountry] || current.timezone) : current.timezone),
    currency: isValidCurrency(currency) ? currency : (countryChanged ? COUNTRY_CURRENCIES[nextCountry] : current.currency),
    locale: getLocale() === 'bn' ? 'bn-BD' : `en-${nextCountry}`,
  }
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(COUNTRY_STORAGE_KEY, next.country)
      window.localStorage.setItem(TIMEZONE_STORAGE_KEY, next.timezone)
      window.localStorage.setItem(CURRENCY_STORAGE_KEY, next.currency)
      if (manualTimezone && isValidTimeZone(timezone)) window.localStorage.setItem('shopno_timezone_manual', '1')
    } catch {}
    window.dispatchEvent(new Event(CHANGE_PREFERENCES_EVENT))
  }
  return next
}

// Cloudflare's same-origin trace provides a country code without exposing the
// visitor IP to a third-party geolocation service.
export async function detectAndApplyRegionalPreferences({ force = false } = {}) {
  if (typeof window === 'undefined') return DEFAULT_REGIONAL_PREFERENCES
  const hasSavedCountry = !!window.localStorage.getItem(COUNTRY_STORAGE_KEY)
  const timezone = browserTimezone()
  const manualTimezone = window.localStorage.getItem('shopno_timezone_manual') === '1'
  const selectedTimezone = manualTimezone ? getRegionalPreferences().timezone : timezone
  let ipCountry = null
  try {
    const response = await fetch('/cdn-cgi/trace', { credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(2500) })
    if (response.ok) {
      const trace = await response.text()
      ipCountry = trace.match(/^loc=([A-Z]{2})$/m)?.[1] || null
    }
  } catch {}
  // Prefer a recognized device time zone when the visitor explicitly asks
  // to detect again. This avoids VPN/proxy egress locations overriding the
  // device's configured local region. Cloudflare remains the first fallback.
  const deviceCountry = countryFromTimezone(timezone)
  if ((force || !hasSavedCountry) && deviceCountry) {
    return setRegionalPreferences({ country: deviceCountry, timezone: selectedTimezone })
  }
  if (ipCountry && COUNTRY_CURRENCIES[ipCountry] && (force || !hasSavedCountry)) {
    return setRegionalPreferences({ country: ipCountry, timezone: selectedTimezone })
  }
  if (force || !hasSavedCountry) {
    const browserCountry = browserRegion() || 'US'
    return setRegionalPreferences({ country: browserCountry, timezone: selectedTimezone })
  }
  if (!manualTimezone) setRegionalPreferences({ timezone: selectedTimezone })
  return getRegionalPreferences()
}

export function useRegionalPreferences() {
  const [preferences, setPreferences] = useState(getRegionalPreferences)
  useEffect(() => {
    const update = () => setPreferences(getRegionalPreferences())
    window.addEventListener(CHANGE_PREFERENCES_EVENT, update)
    return () => window.removeEventListener(CHANGE_PREFERENCES_EVENT, update)
  }, [])
  return preferences
}
