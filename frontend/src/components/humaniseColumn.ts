// Units that end real column names (schema_catalog.yaml: market_value_in_eur, height_in_cm, foreigners_percentage).
const UNITS: Record<string, string> = { eur: 'EUR', cm: 'cm', percentage: '%' }

/** `market_value_in_eur` -> `Market value (EUR)`: spaces for underscores, a capital, a trailing unit in brackets. */
export function humaniseColumn(column: string) {
  const words = column.split('_')
  const last = words.at(-1)!
  const unit = words.length > 1 && Object.hasOwn(UNITS, last) ? UNITS[last] : undefined
  if (unit) {
    words.pop()
    if (words.at(-1) === 'in') words.pop()
  }
  const text = words.join(' ')
  const title = text.charAt(0).toUpperCase() + text.slice(1)
  return unit ? `${title} (${unit})` : title
}
