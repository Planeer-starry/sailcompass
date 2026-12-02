import { get, post } from '@/api/client'

export interface SkillUsage {
  feature: string
  prompt: string
  endpoint: string
}

export interface ProjectSkill {
  name: string
  description: string
  source: string
  used_in: SkillUsage[]
}

export interface SkillCatalog {
  skills: ProjectSkill[]
  total: number
  generated_at?: string
}

export function getSkills(signal?: AbortSignal): Promise<SkillCatalog> {
  return get<SkillCatalog>('/api/v1/skills', { signal })
}

export interface ImportedSkill {
  id: string
  name: string
  description: string
  original_filename: string
}

const importsPath = '/api/v1/skills/imports'

export function getSkillImports(signal: AbortSignal) {
  return get<{ can_import: boolean; items: ImportedSkill[] }>(importsPath, { signal })
}

export function importSkill(file: File, signal: AbortSignal) {
  const body = new FormData()
  body.append('file', file)
  return post<{ item: ImportedSkill }>(importsPath, body, { signal })
}
