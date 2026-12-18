/**
 * Bangladesh company directory: software houses, IT/telecom companies, banks (IT jobs) and
 * government IT bodies, with their website and, where known, their careers page.
 *
 * Every card also gets a LinkedIn and a Bdjobs search for the company name, so a user can still
 * find openings when a company has no careers page of its own (most banks post only on Bdjobs).
 *
 * To add a company, append an entry below. Keep URLs https and point `careers` at the page that
 * lists open jobs, not a news post about one circular.
 */
import { bdjobsItSearch } from '@/lib/quickLinks'

export type CompanyCategory = 'software' | 'product' | 'telecom' | 'bank' | 'govt'

export interface Company {
  name: string
  category: CompanyCategory
  website: string
  /** Official careers / jobs page, if the company has one. */
  careers?: string
  /** What they do, in a few words. */
  note: string
}

export const CATEGORY_LABELS: Record<CompanyCategory, string> = {
  software: 'Software companies',
  product: 'Startups & product companies',
  telecom: 'Telecom, ISP & IT services',
  bank: 'Banks & finance (IT jobs)',
  govt: 'Government & public IT',
}

export const CATEGORY_ORDER: CompanyCategory[] = ['software', 'product', 'telecom', 'bank', 'govt']

export const COMPANIES: Company[] = [
  // Software companies (services, outsourcing, enterprise software)
  { name: 'Brain Station 23', category: 'software', website: 'https://brainstation-23.com', note: 'One of the largest BD software houses; .NET, Java, PHP, mobile' },
  { name: 'BJIT', category: 'software', website: 'https://bjitgroup.com', careers: 'https://bjitgroup.com/career', note: 'Software outsourcing, many Japan clients' },
  { name: 'Therap (BD)', category: 'software', website: 'https://www.therapbd.com', careers: 'https://therap.recruiterbox.com', note: 'Java healthcare SaaS (US product)' },
  { name: 'SELISE Digital Platforms', category: 'software', website: 'https://selisegroup.com', note: 'Swiss-Bangladeshi software company' },
  { name: 'Enosis Solutions', category: 'software', website: 'https://www.enosisbd.com', note: 'Software outsourcing for US/EU clients' },
  { name: 'Cefalo Bangladesh', category: 'software', website: 'https://www.cefalo.com', note: 'Norwegian-Bangladeshi software company' },
  { name: 'Kaz Software', category: 'software', website: 'https://kaz.com.bd', note: 'Custom software and outsourcing' },
  { name: 'Vivasoft', category: 'software', website: 'https://vivasoftltd.com', note: 'Go, JavaScript, cloud outsourcing' },
  { name: 'Tiger IT Bangladesh', category: 'software', website: 'https://www.tigerit.com', note: 'Biometrics, identity and e-government systems' },
  { name: 'DataSoft Systems', category: 'software', website: 'https://datasoft-bd.com', note: 'Banking, IoT and enterprise software' },
  { name: 'Southtech Group', category: 'software', website: 'https://www.southtechgroup.com', note: 'Core banking and enterprise software' },
  { name: 'LEADS Corporation', category: 'software', website: 'https://www.leads-bd.com', note: 'Banking software and cybersecurity' },
  { name: 'Dohatec New Media', category: 'software', website: 'https://www.dohatec.com.bd', note: 'E-government and e-procurement systems' },
  { name: 'REVE Systems', category: 'software', website: 'https://www.revesoft.com', note: 'VoIP, telecom and cybersecurity software' },
  { name: 'Spectrum Engineering Consortium', category: 'software', website: 'https://www.spectrum-bd.com', note: 'Enterprise IT solutions and integration' },
  { name: 'Divine IT', category: 'software', website: 'https://www.divineit.net', note: 'ERP (Prism ERP) and business software' },
  { name: 'Nascenia', category: 'software', website: 'https://www.nascenia.com', note: 'Ruby on Rails, web and mobile outsourcing' },
  { name: 'Riseup Labs', category: 'software', website: 'https://riseuplabs.com', note: 'Software, games and digital services' },
  { name: 'Kona Software Lab', category: 'software', website: 'https://konasl.com', note: 'Fintech, mobile banking and payment software' },
  { name: 'Craftsmen', category: 'software', website: 'https://www.craftsmenltd.com', note: 'Software development for Nordic and global clients' },
  { name: 'BitMascot', category: 'software', website: 'https://www.bitmascot.com', note: 'Java, web and mobile development' },
  { name: 'Synesis IT', category: 'software', website: 'https://synesisit.com.bd', note: 'Health, government and enterprise software' },
  { name: 'Genex Infosystems', category: 'software', website: 'https://genexinfosys.com', note: 'Contact centre, BPO and IT services' },
  { name: 'AppsCode', category: 'software', website: 'https://appscode.com', note: 'Kubernetes and cloud-native products (Go)' },
  { name: 'Inument', category: 'software', website: 'https://inument.com', careers: 'https://inument.com/careers/', note: 'Web and mobile development' },
  { name: 'Hawar IT', category: 'software', website: 'https://www.hawarit.com', careers: 'https://www.hawarit.com/career-at-hawarit/', note: 'Software and IT services' },
  { name: 'Xponent InfoSystem', category: 'software', website: 'https://www.xponent.com.bd', careers: 'https://www.xponent.com.bd/jobs', note: 'Software company in Chattogram' },
  { name: 'CodersBucket', category: 'software', website: 'https://codersbucket.com', careers: 'https://codersbucket.com/jobs/', note: 'Web development, internships' },
  { name: 'Samsung R&D Institute Bangladesh', category: 'software', website: 'https://research.samsung.com/srbd', note: 'Samsung research centre in Dhaka; mobile and AI' },
  { name: 'Optimizely (Dhaka)', category: 'software', website: 'https://www.optimizely.com', careers: 'https://careers.optimizely.com', note: 'Global digital experience platform with a Dhaka office' },
  { name: 'Field Nation (Dhaka)', category: 'software', website: 'https://fieldnation.com', careers: 'https://jobs.lever.co/fieldnation?location=Dhaka', note: 'US work marketplace with a Dhaka engineering team' },
  { name: 'Hogarth Dhaka', category: 'software', website: 'https://www.hogarth.com', careers: 'https://www.hogarth.com/careers', note: 'Global creative production, Dhaka studio' },
  { name: 'Augmedix Bangladesh', category: 'software', website: 'https://augmedix.com', note: 'US healthcare tech with a large Dhaka team' },
  { name: 'Monstarlab Bangladesh', category: 'software', website: 'https://monstar-lab.com', note: 'Global digital consultancy with a Dhaka office' },

  // Startups and product companies
  { name: 'bKash', category: 'product', website: 'https://www.bkash.com', careers: 'https://www.bkash.com/en/career', note: 'Mobile financial service (MFS); posts tech jobs on LinkedIn' },
  { name: 'Nagad', category: 'product', website: 'https://nagad.com.bd', note: 'Mobile financial service (MFS); posts jobs on LinkedIn and Bdjobs' },
  { name: 'Pathao', category: 'product', website: 'https://pathao.com', careers: 'https://career.pathao.com', note: 'Ride sharing, delivery and fintech' },
  { name: 'Chaldal', category: 'product', website: 'https://chaldal.com', careers: 'https://chaldal.tech', note: 'Online grocery; separate engineering and careers site' },
  { name: 'ShopUp', category: 'product', website: 'https://www.shopup.org', careers: 'https://www.shopup.org/job-postings', note: 'B2B commerce platform' },
  { name: 'Daraz Bangladesh', category: 'product', website: 'https://www.daraz.com.bd', note: 'E-commerce marketplace (Alibaba group)' },
  { name: 'foodpanda Bangladesh', category: 'product', website: 'https://www.foodpanda.com.bd', careers: 'https://careers.deliveryhero.com', note: 'Food delivery (Delivery Hero group)' },
  { name: 'Shohoz', category: 'product', website: 'https://www.shohoz.com', note: 'Ticketing and travel platform' },
  { name: 'TallyKhata', category: 'product', website: 'https://tallykhata.com', note: 'Digital ledger and payments for small shops' },
  { name: 'Hishabee', category: 'product', website: 'https://hishabee.io', note: 'Business app and fintech for SMEs' },
  { name: '10 Minute School', category: 'product', website: 'https://10minuteschool.com', note: 'Edtech platform' },
  { name: 'Shikho', category: 'product', website: 'https://shikho.com', note: 'Edtech platform' },
  { name: 'iFarmer', category: 'product', website: 'https://ifarmer.asia', note: 'Agritech and farm finance' },
  { name: 'Upay', category: 'product', website: 'https://www.upaybd.com', note: 'Mobile financial service (UCB group)' },
  { name: 'shurjoPay', category: 'product', website: 'https://shurjopay.com.bd', note: 'Payment gateway' },
  { name: 'RedX', category: 'product', website: 'https://redx.com.bd', note: 'Logistics and delivery platform (ShopUp group)' },
  { name: 'Paperfly', category: 'product', website: 'https://paperfly.com.bd', note: 'E-commerce logistics' },
  { name: 'Truck Lagbe', category: 'product', website: 'https://trucklagbe.com', note: 'Truck booking and logistics app' },
  { name: 'Bongo', category: 'product', website: 'https://bongobd.com', note: 'Video streaming platform' },
  { name: 'Arogga', category: 'product', website: 'https://www.arogga.com', note: 'Online pharmacy and health-tech' },
  { name: 'Praava Health', category: 'product', website: 'https://praavahealth.com', note: 'Healthcare provider with its own digital platform' },
  { name: 'Sheba Platform', category: 'product', website: 'https://www.sheba.xyz', note: 'Service marketplace and SME software' },

  // Telecom, ISP and IT services
  { name: 'Grameenphone', category: 'telecom', website: 'https://www.grameenphone.com', careers: 'https://www.telenor.com/career/', note: 'Largest mobile operator; jobs listed on Telenor careers' },
  { name: 'Robi Axiata', category: 'telecom', website: 'https://www.robi.com.bd', note: 'Mobile operator' },
  { name: 'Banglalink', category: 'telecom', website: 'https://www.banglalink.net', note: 'Mobile operator (VEON)' },
  { name: 'Teletalk', category: 'telecom', website: 'https://www.teletalk.com.bd', note: 'State-owned mobile operator' },
  { name: 'SSL Wireless', category: 'telecom', website: 'https://www.sslwireless.com', note: 'Payment gateway (SSLCOMMERZ) and telecom VAS' },
  { name: 'Link3 Technologies', category: 'telecom', website: 'https://www.link3.net', note: 'ISP and data centre' },
  { name: 'Amber IT', category: 'telecom', website: 'https://www.amberit.com.bd', note: 'ISP and IT services' },
  { name: 'Fiber@Home', category: 'telecom', website: 'https://www.fiberathome.net', note: 'Nationwide fibre network' },
  { name: 'Summit Communications', category: 'telecom', website: 'https://www.summitcommunications.net', note: 'Fibre network and data centre' },
  { name: 'ADN Telecom', category: 'telecom', website: 'https://www.adntel.com.bd', note: 'ISP, data centre and IT services' },
  { name: 'BDCOM Online', category: 'telecom', website: 'https://www.bdcom.com', note: 'ISP and system integration' },
  { name: 'IBCS-PRIMAX Software', category: 'telecom', website: 'https://www.ibcs-primax.com', note: 'IT services and enterprise solutions' },
  { name: 'Smart Technologies (BD)', category: 'telecom', website: 'https://www.smartbd.com', note: 'IT hardware, networking and cloud' },
  { name: 'Global Brand', category: 'telecom', website: 'https://www.globalbrand.com.bd', note: 'IT hardware distribution and services' },

  // Banks and finance (IT, software and security roles)
  { name: 'Bangladesh Bank', category: 'bank', website: 'https://www.bb.org.bd', careers: 'https://erecruitment.bb.org.bd/', note: "Central bank; also Bankers' Selection Committee circulars for state banks" },
  { name: 'Sonali Bank', category: 'bank', website: 'https://www.sonalibank.com.bd', careers: 'https://erecruitment.bb.org.bd/', note: 'State-owned; IT posts via the Bankers Selection Committee' },
  { name: 'Janata Bank', category: 'bank', website: 'https://www.jb.com.bd', careers: 'https://erecruitment.bb.org.bd/', note: 'State-owned; IT posts via the Bankers Selection Committee' },
  { name: 'Agrani Bank', category: 'bank', website: 'https://www.agranibank.org', careers: 'https://erecruitment.bb.org.bd/', note: 'State-owned; IT posts via the Bankers Selection Committee' },
  { name: 'Rupali Bank', category: 'bank', website: 'https://www.rupalibank.com.bd', careers: 'https://erecruitment.bb.org.bd/', note: 'State-owned; IT posts via the Bankers Selection Committee' },
  { name: 'Bangladesh Krishi Bank', category: 'bank', website: 'https://www.krishibank.org.bd', careers: 'https://erecruitment.bb.org.bd/', note: 'State-owned specialised bank' },
  { name: 'BASIC Bank', category: 'bank', website: 'https://www.basicbanklimited.com', careers: 'https://erecruitment.bb.org.bd/', note: 'State-owned bank' },
  { name: 'BRAC Bank', category: 'bank', website: 'https://www.bracbank.com', note: 'Private bank; strong digital banking team' },
  { name: 'Eastern Bank (EBL)', category: 'bank', website: 'https://www.ebl.com.bd', careers: 'https://ebl.bdjobs.com', note: 'Private bank; ICT division hires often' },
  { name: 'The City Bank', category: 'bank', website: 'https://www.thecitybank.com', note: 'Private bank' },
  { name: 'Dutch-Bangla Bank', category: 'bank', website: 'https://www.dutchbanglabank.com', careers: 'https://app.dutchbanglabank.com/Online_Job', note: 'Private bank; large IT and ATM network' },
  { name: 'Prime Bank', category: 'bank', website: 'https://www.primebank.com.bd', note: 'Private bank' },
  { name: 'Mutual Trust Bank', category: 'bank', website: 'https://www.mutualtrustbank.com', note: 'Private bank' },
  { name: 'Islami Bank Bangladesh', category: 'bank', website: 'https://www.islamibankbd.com', note: 'Largest private bank' },
  { name: 'Pubali Bank', category: 'bank', website: 'https://www.pubalibangla.com', note: 'Private bank' },
  { name: 'United Commercial Bank (UCB)', category: 'bank', website: 'https://www.ucb.com.bd', note: 'Private bank' },
  { name: 'Southeast Bank', category: 'bank', website: 'https://www.southeastbank.com.bd', note: 'Private bank' },
  { name: 'Bank Asia', category: 'bank', website: 'https://www.bankasia-bd.com', note: 'Private bank' },
  { name: 'Dhaka Bank', category: 'bank', website: 'https://www.dhakabankltd.com', note: 'Private bank' },
  { name: 'Jamuna Bank', category: 'bank', website: 'https://www.jamunabankbd.com', note: 'Private bank' },
  { name: 'Trust Bank', category: 'bank', website: 'https://www.tblbd.com', note: 'Private bank' },
  { name: 'ONE Bank', category: 'bank', website: 'https://www.onebank.com.bd', note: 'Private bank' },
  { name: 'Mercantile Bank', category: 'bank', website: 'https://www.mblbd.com', note: 'Private bank' },
  { name: 'AB Bank', category: 'bank', website: 'https://www.abbl.com', note: 'Private bank' },
  { name: 'NCC Bank', category: 'bank', website: 'https://www.nccbank.com.bd', note: 'Private bank' },
  { name: 'Premier Bank', category: 'bank', website: 'https://www.premierbankltd.com', note: 'Private bank' },
  { name: 'Shahjalal Islami Bank', category: 'bank', website: 'https://www.sjiblbd.com', note: 'Private bank' },
  { name: 'Al-Arafah Islami Bank', category: 'bank', website: 'https://www.aibl.com.bd', note: 'Private bank' },
  { name: 'IFIC Bank', category: 'bank', website: 'https://www.ificbank.com.bd', note: 'Private bank' },
  { name: 'Midland Bank', category: 'bank', website: 'https://www.midlandbankbd.net', note: 'Private bank' },
  { name: 'Community Bank Bangladesh', category: 'bank', website: 'https://www.communitybankbd.com', note: 'Private bank' },
  { name: 'Standard Chartered Bangladesh', category: 'bank', website: 'https://www.sc.com/bd', careers: 'https://www.sc.com/en/careers/', note: 'Foreign bank; global tech hub roles in Dhaka' },
  { name: 'HSBC Bangladesh', category: 'bank', website: 'https://www.hsbc.com.bd', careers: 'https://www.hsbc.com/careers', note: 'Foreign bank' },
  { name: 'Citibank Bangladesh', category: 'bank', website: 'https://www.citibank.com', careers: 'https://jobs.citi.com/location/dhaka-jobs/287/1210997-1337179-1185241/4', note: 'Foreign bank; Dhaka jobs on Citi careers' },
  { name: 'IDLC Finance', category: 'bank', website: 'https://idlc.com', note: 'Largest non-bank financial institution' },
  { name: 'LankaBangla Finance', category: 'bank', website: 'https://www.lankabd.com', note: 'Non-bank financial institution and brokerage' },

  // Government and public IT bodies
  { name: 'Bangladesh Computer Council (BCC)', category: 'govt', website: 'https://bcc.gov.bd', careers: 'https://alljobs.teletalk.com.bd/', note: 'Government ICT agency; circulars via Teletalk' },
  { name: 'a2i (Aspire to Innovate)', category: 'govt', website: 'https://a2i.gov.bd', note: 'Government digital services programme' },
  { name: 'BTCL', category: 'govt', website: 'https://btcl.com.bd', careers: 'https://alljobs.teletalk.com.bd/', note: 'State-owned telecom company' },
  { name: 'BPSC (BCS and non-cadre IT posts)', category: 'govt', website: 'https://bpsc.gov.bd', careers: 'https://bpsc.teletalk.com.bd/', note: 'Public Service Commission; programmer and ICT posts' },
]

/** LinkedIn job search for one company in Bangladesh. */
export function linkedinJobsUrl(company: string): string {
  return `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(company)}&location=Bangladesh`
}

/** Bdjobs IT job search for one company. Drops bracketed bits like "(BD)" so the search is not too narrow. */
export function bdjobsCompanyUrl(company: string): string {
  return bdjobsItSearch(company.replace(/\s*\(.*?\)\s*/g, ' ').trim())
}

export function filterCompanies(list: Company[], query: string, category: CompanyCategory | 'all'): Company[] {
  const q = query.trim().toLowerCase()
  return list.filter(
    (c) => (category === 'all' || c.category === category) && (!q || c.name.toLowerCase().includes(q) || c.note.toLowerCase().includes(q)),
  )
}
