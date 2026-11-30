import { AlertCircle } from 'lucide-react'
import { useState } from 'react'

import { DocumentWorkspace, type EditorProps } from '@/components/DocumentWorkspace'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

interface Item { question: string; answer: string; needs_input: boolean; notes: string[]; approved: boolean }

function AnswersEditor({ doc, onSave, saving }: EditorProps) {
  const [items, setItems] = useState<Item[]>((doc.content.items as Item[]) ?? [])
  return (
    <div className="grid gap-5">
      {items.map((item, i) => (
        <div key={item.question} className="grid gap-2">
          <Label htmlFor={`a-${i}`}>{item.question}</Label>
          <Textarea
            id={`a-${i}`}
            rows={3}
            value={item.answer}
            placeholder="Write your answer"
            onChange={(e) => setItems((all) => all.map((x, j) => (j === i ? { ...x, answer: e.target.value } : x)))}
          />
          {item.notes.map((n) => (
            <p key={n} className="flex items-center gap-1.5 text-xs text-amber-700 dark:text-amber-300"><AlertCircle className="size-3.5" /> {n}</p>
          ))}
        </div>
      ))}
      <Button className="w-fit" variant="secondary" loading={saving} onClick={() => onSave({ items })}>Save edits</Button>
    </div>
  )
}

export default function AnswersPage() {
  const [custom, setCustom] = useState('')
  return (
    <DocumentWorkspace
      title="Application Question Assistant"
      description="Draft answers to common application questions from your verified information. Gaps are flagged for you to fill in."
      docType="answers"
      generateLabel="Prepare answers"
      controls={
        <Textarea
          aria-label="Custom questions"
          rows={1}
          className="min-h-9 md:w-80"
          placeholder="Optional: your own questions, one per line"
          value={custom}
          onChange={(e) => setCustom(e.target.value)}
        />
      }
      generateBody={() => {
        const questions = custom.split('\n').map((q) => q.trim()).filter(Boolean)
        return { questions: questions.length ? questions : null }
      }}
      Editor={AnswersEditor}
    />
  )
}
