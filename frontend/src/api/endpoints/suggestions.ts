import { post } from '@/api/client'

export interface ProductSuggestionPayload {
  category: 'feature' | 'experience' | 'other'
  content: string
}

export function submitProductSuggestion(
  body: ProductSuggestionPayload & { submission_id: string },
  signal: AbortSignal,
) {
  return post<{ id: string }>('/api/v1/suggestions', body, { signal })
}
