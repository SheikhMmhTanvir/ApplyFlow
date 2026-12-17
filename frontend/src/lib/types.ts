export type RemoteType = 'remote' | 'hybrid' | 'onsite' | 'unknown'
export type EmploymentType = 'full_time' | 'part_time' | 'internship' | 'contract' | 'temporary' | 'unknown'
export type ExperienceLevel = 'internship' | 'entry' | 'junior' | 'mid' | 'senior' | 'lead' | 'unknown'
export type RemotePreference = 'remote_only' | 'hybrid' | 'onsite' | 'any'
export type ApplicationStatus =
  | 'saved'
  | 'interested'
  | 'preparing'
  | 'ready_to_apply'
  | 'applied'
  | 'assessment'
  | 'interview'
  | 'offer'
  | 'rejected'
  | 'withdrawn'

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface EducationItem {
  institution: string
  degree: string
  field_of_study: string
  start_year: number | null
  end_year: number | null
  grade: string
}
export interface ExperienceItem {
  title: string
  company: string
  location: string
  start_date: string
  end_date: string
  current: boolean
  description: string
  highlights: string[]
}
export interface ProjectItem {
  name: string
  description: string
  technologies: string[]
  url: string
  highlights: string[]
}
export interface CertificationItem {
  name: string
  issuer: string
  date: string
  url: string
}

export interface Profile {
  id: string
  full_name: string
  email: string
  phone: string
  location: string
  linkedin_url: string
  github_url: string
  portfolio_url: string
  summary: string
  university: string
  degree: string
  graduation_year: number | null
  cgpa: string
  education: EducationItem[]
  experience: ExperienceItem[]
  projects: ProjectItem[]
  certifications: CertificationItem[]
  skills: string[]
  preferred_job_titles: string[]
  preferred_locations: string[]
  remote_preference: RemotePreference
  min_salary: number | null
  salary_currency: string
  employment_types: string[]
  availability: string
  completeness: number
  updated_at: string
}

export interface Resume {
  id: string
  label: string
  original_filename: string
  file_type: 'pdf' | 'docx'
  size_bytes: number
  sha256: string
  is_default: boolean
  parse_status: 'pending' | 'parsed' | 'no_text' | 'failed'
  parse_error: string
  parsed_at: string | null
  corrected_by_user: boolean
  created_at: string
}
export interface ResumeDetail extends Resume {
  extracted_text: string
  parsed_data: Record<string, unknown>
}

export interface MatchBrief {
  id: string
  overall_score: number
  skill_score: number
  title_score: number
  location_score: number
  experience_score: number
}

export interface Job {
  id: string
  source_id: string
  source_name: string
  source_type: string
  external_id: string
  title: string
  company: string
  location: string
  salary_min: number | null
  salary_max: number | null
  salary_currency: string
  salary_period: string
  employment_type: EmploymentType
  experience_level: ExperienceLevel
  remote_type: RemoteType
  required_years: number | null
  posted_at: string | null
  deadline: string | null
  apply_url: string
  first_discovered_at: string
  updated_at: string
  is_active: boolean
  duplicate_of_id: string | null
  required_skills: string[]
  preferred_skills: string[]
  match: MatchBrief | null
  application_id: string | null
  application_status: ApplicationStatus | null
}
export interface JobDetail extends Job {
  description: string
  duplicates: { id: string; source: string; apply_url: string }[]
}

export interface Match {
  id: string
  job_id: string
  job_title: string
  company: string
  location: string
  remote_type: RemoteType
  overall_score: number
  skill_score: number
  title_score: number
  location_score: number
  experience_score: number
  weights: Record<string, number>
  matched_skills: string[]
  missing_skills: string[]
  matched_preferred_skills: string[]
  missing_preferred_skills: string[]
  required_qualifications: string[]
  experience_gaps: string[]
  location_compatibility: string
  explanation: string
  ai_explanation: string
  application_id: string | null
  updated_at: string
}

export interface Source {
  id: string
  name: string
  source_type: string
  config: Record<string, unknown>
  enabled: boolean
  min_request_interval_seconds: number
  last_synced_at: string | null
  last_sync_status: string
  job_count: number
  created_at: string
}
export interface SourceCatalog {
  adapters: { type: string; description: string; config_schema: Record<string, unknown> }[]
  presets: { name: string; source_type: string; config: Record<string, unknown>; note: string }[]
}
export interface SyncRun {
  id: string
  source_id: string
  source_name: string
  status: 'running' | 'success' | 'partial' | 'failed'
  trigger: string
  started_at: string
  finished_at: string | null
  fetched_count: number
  created_count: number
  updated_count: number
  unchanged_count: number
  duplicate_count: number
  error_count: number
  pages_fetched: number
  error_message: string
}
export interface SyncResult {
  source?: string
  source_id: string
  status: string
  created?: number
  updated?: number
  duplicates?: number
  fetched?: number
  errors?: string[]
}

export interface AppEvent {
  id: string
  event_type: string
  from_status: string
  to_status: string
  message: string
  data: Record<string, unknown>
  created_at: string
}
export type DocType = 'tailored_resume' | 'cover_letter' | 'answers'
export interface AppDocument {
  id: string
  application_id: string
  doc_type: DocType
  version: number
  title: string
  tone: string
  content: Record<string, unknown>
  generated_by: string
  status: 'draft' | 'approved'
  edited_by_user: boolean
  warnings: string[]
  created_at: string
  updated_at: string
}
export interface Application {
  id: string
  job_id: string
  job_title: string
  company: string
  location: string
  apply_url: string
  source_name: string
  status: ApplicationStatus
  notes: string
  match_score: number | null
  applied_at: string | null
  deadline: string | null
  next_follow_up_at: string | null
  interview_dates: string[]
  submission_method: string
  submission_confirmed: boolean
  submission_reference: string
  resume_id: string | null
  board_position: number
  document_count: number
  created_at: string
  updated_at: string
}
export interface ApplicationDetail extends Application {
  events: AppEvent[]
  documents: AppDocument[]
}

export interface AutomationRun {
  id: string
  kind: string
  status: 'running' | 'success' | 'failed' | 'blocked' | 'skipped'
  trigger: string
  application_id: string | null
  started_at: string
  finished_at: string | null
  log: Record<string, unknown>[]
  result: Record<string, unknown>
  error_message: string
  evidence_path: string
}

export interface Notification {
  id: string
  kind: string
  title: string
  body: string
  link: string
  read_at: string | null
  created_at: string
}
export interface Reminder {
  id: string
  kind: string
  due_at: string
  message: string
  application_id: string | null
}

export interface AnalyticsSummary {
  total_jobs_discovered: number
  open_jobs: number
  duplicates_prevented: number
  jobs_matching_profile: number
  match_threshold: number
  average_match_score: number | null
  applications_total: number
  jobs_saved: number
  applications_prepared: number
  applications_submitted: number
  responses: number
  interviews: number
  offers: number
  rejections: number
  response_rate: number | null
  interview_conversion_rate: number | null
  by_status: Record<ApplicationStatus, number>
  pending_applications: number
}
export interface SourceStat {
  source_id: string
  source: string
  type: string
  jobs: number
  open_jobs: number
  duplicates: number
  applications: number
}
export interface WeekActivity {
  week_start: string
  created: number
  applied: number
  interviews: number
  discovered: number
}

export interface AppSettings {
  match_weights: Record<'skills' | 'title' | 'location' | 'experience', number>
  match_threshold: number
  automation_level: number
  auto_save_threshold: number
  email_notifications?: boolean
  runtime: Record<string, unknown>
}

export interface SavedSearch {
  id: string
  name: string
  filters: Record<string, unknown>
  created_at: string
}
