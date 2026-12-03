import { get, patch, post } from '@/api/client'

export interface SkillLifecycle {
  id: string
  enabled: boolean
  revision: number
}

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
  lifecycle?: SkillLifecycle
}

export interface SkillCatalog {
  skills: ProjectSkill[]
  total: number
  generated_at?: string
  can_manage?: boolean
}

export function getSkills(signal?: AbortSignal): Promise<SkillCatalog> {
  return get<SkillCatalog>('/api/v1/skills', { signal })
}

export interface ImportedSkill {
  id: string
  name: string
  description: string
  original_filename: string
  lifecycle?: SkillLifecycle
}

const importsPath = '/api/v1/skills/imports'

export function getSkillImports(signal: AbortSignal) {
  return get<{ can_import: boolean; can_manage?: boolean; items: ImportedSkill[] }>(importsPath, { signal })
}

export function importSkill(file: File, signal: AbortSignal) {
  const body = new FormData()
  body.append('file', file)
  return post<{ item: ImportedSkill }>(importsPath, body, { signal })
}

export function setSkillEnabled(
  scope: 'project' | 'personal',
  skill: SkillLifecycle,
  enabled: boolean,
  signal: AbortSignal,
): Promise<{ lifecycle: SkillLifecycle }> {
  const base = scope === 'project' ? '/api/v1/skills/project' : importsPath
  return patch(base + '/' + encodeURIComponent(skill.id) + '/lifecycle', {
    enabled,
    expected_revision: skill.revision,
  }, { signal })
}
