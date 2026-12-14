import type { Medication } from './api'

type Props = { meds: Medication[]; selected: number | null; onSelect: (i: number) => void }

export function MedTable({ meds, selected, onSelect }: Props) {
  if (meds.length === 0) return <p>No medications found.</p>
  return (
    <table>
      <thead>
        <tr>
          {['Medication', 'Dose', 'Frequency', 'Start', 'Prescriber', 'Status', 'Pages'].map((h) => (
            <th key={h}>{h}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {meds.map((m, i) => (
          <tr key={i} className={i === selected ? 'selected' : ''} onClick={() => onSelect(i)}>
            <td>{m.medication}</td>
            <td>{m.dose}</td>
            <td>{m.frequency}</td>
            <td>{m.start_date ?? '-'}</td>
            <td>{m.prescriber ?? '-'}</td>
            <td>{m.status}</td>
            <td>{m.pages.join(', ')}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
