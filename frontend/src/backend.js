// Everything the pages need from the Python backend that is NOT already in api.js.
//
// Before, the Dashboard, Expenses, Bank accounts and Settings pages kept their data in
// localStorage (money-expenses, money-budget, money-bank-accounts, money-settings), so it
// stayed in one browser and was never saved. These helpers read and save the same data
// through the backend (/api/...), which stores it in the database for the signed-in
// person. The pages still use the same shapes as before, so their layout is unchanged.
//
// Nothing is kept in localStorage any more, so one person's numbers can never show up
// for another person who signs in on the same computer.

async function request(method, path, body) {
    let response

    try {
        response = await fetch(`/api${path}`, {
            method,
            headers: body ? { 'Content-Type': 'application/json' } : undefined,
            body: body ? JSON.stringify(body) : undefined,
            credentials: 'same-origin'
        })
    } catch {
        throw new Error('Cannot reach the server. Is the backend running?')
    }

    const data = await response.json().catch(() => ({}))

    if (!response.ok) {
        throw new Error(data.error || 'Something went wrong. Please try again.')
    }

    return data
}

// ---- expenses -----------------------------------------------------------------
// The backend sends {description, amount, category, date, source_label...}; the pages
// use {id, description, amount, category, date, source} where source is "Manual" or "Automated".
function toExpense(item) {
    return {
        id: item.id,
        description: item.description,
        amount: item.amount,
        category: item.category,
        date: item.date,
        source: item.source_label
    }
}

export async function loadExpenses() {
    const data = await request('GET', '/expenses?limit=500')
    return data.expenses.map(toExpense)
}

export async function addExpense({ description, amount, category, date }) {
    const data = await request('POST', '/expenses', {
        description,
        amount,
        category,
        date
    })
    return toExpense(data.expense)
}

export function deleteExpense(id) {
    return request('DELETE', `/expenses/${id}`)
}

// ---- budget plan ----------------------------------------------------------------
// {Groceries: 200, Dining: 100, ...}  (0 for categories that are not in the plan)
export async function loadBudget() {
    const data = await request('GET', '/budget')
    return data.budget.exists ? data.budget.limits : {}
}

export async function saveBudgetPlan(limits) {
    const data = await request('PUT', '/budget', { limits })
    return data.budget.exists ? data.budget.limits : {}
}

// ---- bank accounts / cards ----------------------------------------------------
// Plaid accounts and accounts typed in on the Profile / Expenses pages, in the shape
// the bank pages already read: {name, subtype, mask, current_balance}
export async function loadAccounts() {
    const data = await request('GET', '/accounts')
    return data.accounts
}

// ---- settings -------------------------------------------------------------------
// The page's names -> the backend's names
const SETTING_NAMES = {
    language: 'language',
    dateFormat: 'date_format',
    weekStartsOn: 'week_start',
    emailNotifications: 'email_notifications',
    budgetAlerts: 'budget_alerts'
}

function toPageSettings(settings) {
    return {
        language: settings.language_label,
        dateFormat: settings.date_format,
        weekStartsOn: settings.week_starts_on,
        emailNotifications: settings.email_notifications,
        budgetAlerts: settings.budget_alerts
    }
}

export async function loadSettings() {
    const data = await request('GET', '/settings')
    return toPageSettings(data.settings)
}

export async function saveSetting(name, value) {
    const data = await request('PUT', '/settings', {
        [SETTING_NAMES[name]]: value
    })
    return toPageSettings(data.settings)
}


// ---- Plaid ----------------------------------------------------------------------
// Unhooks Plaid: removes the linked banks and everything pulled from Plaid.
export function disconnectPlaid() {
    return request('DELETE', '/plaid/connection')
}
