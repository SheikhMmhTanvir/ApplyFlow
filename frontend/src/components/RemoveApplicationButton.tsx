import { BookmarkX, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { Button, type ButtonProps } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/dialog'
import { useDeleteApplication } from '@/lib/queries'

/**
 * Unsave a job / remove an application from the tracker queue, after a confirmation.
 * Only offer it for applications that have not been submitted: the API refuses the rest.
 */
export function RemoveApplicationButton({
  applicationId,
  jobTitle,
  mode = 'unsave',
  onRemoved,
  iconOnly,
  size = 'sm',
  variant = 'ghost',
  className,
}: {
  applicationId: string
  jobTitle: string
  mode?: 'unsave' | 'remove'
  onRemoved?: () => void
  iconOnly?: boolean
  size?: ButtonProps['size']
  variant?: ButtonProps['variant']
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const remove = useDeleteApplication()
  const text = mode === 'unsave' ? 'Unsave' : 'Remove from tracker'
  const Icon = mode === 'unsave' ? BookmarkX : Trash2
  return (
    <>
      <Button
        size={iconOnly ? 'icon' : size}
        variant={variant}
        className={className}
        aria-label={iconOnly ? `${text}: ${jobTitle}` : undefined}
        title={iconOnly ? text : undefined}
        onClick={() => setOpen(true)}
      >
        <Icon /> {!iconOnly && text}
      </Button>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        destructive
        title={mode === 'unsave' ? 'Unsave this job?' : 'Remove this application?'}
        description={`"${jobTitle}" will be removed from your application tracker, together with its notes, reminders and generated documents. The job itself stays in Job Discovery, so you can save it again later.`}
        confirmLabel={mode === 'unsave' ? 'Unsave' : 'Remove'}
        loading={remove.isPending}
        onConfirm={() =>
          remove.mutate(applicationId, {
            onSuccess: () => {
              setOpen(false)
              onRemoved?.()
            },
          })
        }
      />
    </>
  )
}
