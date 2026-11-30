import { useState } from 'react'

import { DocumentWorkspace, type EditorProps } from '@/components/DocumentWorkspace'
import { Button } from '@/components/ui/button'
import { Select, Textarea } from '@/components/ui/input'

function LetterEditor({ doc, onSave, saving }: EditorProps) {
  const [text, setText] = useState(String(doc.content.text ?? ''))
  return (
    <div className="grid gap-3">
      <Textarea aria-label="Cover letter text" rows={18} value={text} onChange={(e) => setText(e.target.value)} className="leading-relaxed" />
      <Button className="w-fit" variant="secondary" loading={saving} onClick={() => onSave({ text })}>Save edits</Button>
    </div>
  )
}

export default function CoverLettersPage() {
  const [tone, setTone] = useState('professional')
  return (
    <DocumentWorkspace
      title="Cover Letter Generator"
      description="Personalised letters built from your profile, the job and its required skills. Choose a tone, then edit and approve."
      docType="cover_letter"
      generateLabel="Generate cover letter"
      controls={
        <Select aria-label="Tone" className="w-48" value={tone} onChange={(e) => setTone(e.target.value)}>
          <option value="professional">Professional tone</option>
          <option value="concise">Concise tone</option>
          <option value="technical">Technical tone</option>
          <option value="internship">Internship tone</option>
        </Select>
      }
      generateBody={() => ({ tone })}
      Editor={LetterEditor}
    />
  )
}
