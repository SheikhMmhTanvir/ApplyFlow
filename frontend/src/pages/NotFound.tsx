import { Link } from 'react-router-dom'

import { EmptyState } from '@/components/ui/states'
import { Button } from '@/components/ui/button'

export default function NotFoundPage() {
  return <EmptyState pageTitle title="Page not found" description="This page does not exist." action={<Button asChild><Link to="/">Back to dashboard</Link></Button>} />
}
