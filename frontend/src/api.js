// Small wrapper around fetch for talking to the backend.
// Requests go to /api/..., which the Vite dev server forwards to the Python
// API (see vite.config.js).

async function request(method, path, body) {
    let response

    try {
        response = await fetch(`/api${path}`, {
            method,
            headers: body ? { 'Content-Type': 'application/json' } : undefined,
            body: body ? JSON.stringify(body) : undefined,
            credentials: 'same-origin', // send the session cookie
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

export function registerUser({ firstName, lastName, email, password }) {
    return request('POST', '/auth/register', {
        first_name: firstName,
        last_name: lastName,
        email,
        password,
    })
}

export function loginUser({ email, password, rememberMe }) {
    return request('POST', '/auth/login', {
        email,
        password,
        remember_me: rememberMe,
    })
}

export function logoutUser() {
    return request('POST', '/auth/logout')
}

export function getCurrentUser() {
    return request('GET', '/auth/me')
}


export function getProfile() {
    return request('GET', '/profile')
}

export function updateProfile(profile) {
    return request('PUT', '/profile', profile)
}

export function getSettings() {
    return request('GET', '/settings')
}

export function updateSettings(changes) {
    return request('PUT', '/settings', changes)
}

export const PROFILE_UPDATED_EVENT = 'money:profile-updated'

// ---------------------------------------------------------------------------
// Added for the Testing Website copy: the pages below used to keep their data
// in localStorage. These call the Flask backend instead (Back_end/API_ENDPOINTS.md).
// ---------------------------------------------------------------------------

// Expenses: GET /api/expenses?from=YYYY-MM-DD&to=...&limit=...
export function getExpenses(filters = {}) {
    const query = new URLSearchParams()
    Object.entries(filters).forEach(([key, value]) => {
        if (value !== undefined && value !== null && value !== '') {
            query.set(key, value)
        }
    })
    const text = query.toString()
    return request('GET', `/expenses${text ? `?${text}` : ''}`)
}

export function addExpense({ description, amount, category, date, accountId }) {
    return request('POST', '/expenses', {
        description,
        amount,
        category,
        date,
        account_id: accountId || null,
    })
}

export function deleteExpense(id) {
    return request('DELETE', `/expenses/${id}`)
}

// Cards & bank accounts saved for this person (typed in or linked with Plaid)
export function getAccounts() {
    return request('GET', '/accounts')
}

// Monthly budget plan: { budget: { exists, limits: { Groceries: 200, ... } } }
export function getBudget() {
    return request('GET', '/budget')
}

export function saveBudget(limits) {
    return request('PUT', '/budget', { limits })
}

// Plaid
export function createPlaidLinkToken(product) {
    return request('POST', '/plaid/link-token', product ? { product } : {})
}

export function exchangePlaidToken({ publicToken, institutionName, product }) {
    return request('POST', '/plaid/exchange-token', {
        public_token: publicToken,
        institution_name: institutionName || undefined,
        product: product || undefined,
    })
}

export function syncPlaidTransactions() {
    return request('POST', '/plaid/sync')
}

// Disconnect every Plaid-linked bank: removes its accounts, the expenses imported
// from them and its investments. Returns { removed_banks, removed_accounts, removed_expenses }
export function disconnectPlaid() {
    return request('POST', '/plaid/disconnect')
}

export function getInvestments() {
    return request('GET', '/plaid/investments')
}

export function refreshInvestments() {
    return request('POST', '/plaid/investments/refresh')
}
