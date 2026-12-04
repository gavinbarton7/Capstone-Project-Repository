// Date helpers (added for the Testing Website copy).
//
// Why: `new Date().toISOString()` is in UTC. In the evening in the US (e.g. after
// 6 PM in Chicago) UTC is already tomorrow, so a date input defaulted that way
// showed tomorrow's date and the backend rejected the expense as "in the future".
// These helpers use the computer's local date instead.

function pad(number) {
    return String(number).padStart(2, '0')
}

// A Date -> 'YYYY-MM-DD' in local time
export function toLocalISODate(date) {
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

// Today as 'YYYY-MM-DD' in local time
export function todayLocalISO() {
    return toLocalISODate(new Date())
}

// 'YYYY-MM-DD' -> a Date at local midnight (never shifted a day by time zones)
export function parseISODate(text) {
    const [year, month, day] = String(text).split('-').map(Number)
    return new Date(year, (month || 1) - 1, day || 1)
}
