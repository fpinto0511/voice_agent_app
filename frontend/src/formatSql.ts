import { format } from 'sql-formatter'

/** One clause per line for the "Show SQL" view. SQL the formatter cannot read is shown as it came. */
export function formatSql(sql: string): string {
  try {
    return format(sql, { language: 'postgresql' })
  } catch {
    return sql
  }
}
