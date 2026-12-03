import { useEffect, useState } from 'react'
import { addExpense, deleteExpense, getExpenses } from '../api'
import { todayLocalISO } from '../dates'

const EMPTY_SUMMARY = {
    total_spent: 0,
    total_expenses: 0,
    top_category: ''
}

function Expenses() {
    // Saved in the backend (GET/POST/DELETE /api/expenses), not in localStorage
    const [expenses, setExpenses] = useState([])
    const [summary, setSummary] = useState(EMPTY_SUMMARY)
    const [isLoading, setIsLoading] = useState(true)
    const [isSaving, setIsSaving] = useState(false)
    const [loadError, setLoadError] = useState('')

    const [showForm, setShowForm] = useState(false)
    const [errorMessage, setErrorMessage] = useState('')

    const [form, setForm] = useState({
        description: '',
        amount: '',
        category: 'Groceries',
        date: todayLocalISO()
    })

    const categories = [
        'Groceries',
        'Dining',
        'Rent / Mortgage',
        'Utilities',
        'Car',
        'Credit Card',
        'Shopping',
        'Entertainment',
        'Other'
    ]

    function applyExpenses(data) {
        setExpenses(data.expenses || [])
        setSummary(data.summary || EMPTY_SUMMARY)
        setLoadError('')
    }

    function showLoadError(error) {
        setLoadError(error.message)
    }

    async function loadExpenses() {
        try {
            applyExpenses(await getExpenses({ limit: 500 }))
        } catch (error) {
            showLoadError(error)
        }
    }

    useEffect(() => {
        getExpenses({ limit: 500 })
            .then(applyExpenses)
            .catch(showLoadError)
            .finally(() => setIsLoading(false))
    }, [])

    function updateForm(event) {
        const { name, value } = event.target

        setForm(prev => ({
            ...prev,
            [name]: value
        }))
    }

    async function handleSubmit(event) {
        event.preventDefault()

        const amount = Number(form.amount)

        if (!form.description.trim()) {
            setErrorMessage('Enter a description for the expense.')
            return
        }

        if (!amount || amount <= 0) {
            setErrorMessage('Expense amount must be greater than $0.')
            return
        }

        if (!form.date) {
            setErrorMessage('Select a date.')
            return
        }

        if (form.date > todayLocalISO()) {
            setErrorMessage('The date cannot be in the future.')
            return
        }

        setIsSaving(true)

        try {
            await addExpense({
                description: form.description.trim(),
                amount: form.amount,
                category: form.category,
                date: form.date
            })
        } catch (error) {
            setErrorMessage(error.message)
            setIsSaving(false)
            return
        }

        await loadExpenses()

        setForm({
            description: '',
            amount: '',
            category: 'Groceries',
            date: todayLocalISO()
        })

        setErrorMessage('')
        setIsSaving(false)
        setShowForm(false)
    }

    async function handleDelete(id) {
        try {
            await deleteExpense(id)
            await loadExpenses()
        } catch (error) {
            setLoadError(error.message)
        }
    }

    // The three boxes come from the backend's summary (it counts ALL expenses,
    // and lists every tied category, e.g. "Dining, Car")
    const totalSpent = Number(summary.total_spent || 0)
    const totalCount = summary.total_expenses || 0
    const topCategory = summary.top_category || 'None'

    return (
        <div className="dashboard-content expenses-page">

            <div className="dashboard-heading">
                <div>
                    <h1>Expenses</h1>

                    <p>
                        Track your spending and review recent expenses.
                    </p>
                </div>

                <div className="dashboard-actions">
                    <button
                        type="button"
                        className="btn new-budget-button"
                        onClick={() => {
                            setShowForm(!showForm)
                            setErrorMessage('')
                        }}
                    >
                        {showForm ? 'Cancel' : 'Add Expense'}
                    </button>
                </div>
            </div>

            <div className="expense-summary-grid">

                <div className="expense-summary-card">
                    <span>Total spent</span>

                    <strong>
                        ${totalSpent.toLocaleString('en-US', {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2
                    })}
                    </strong>
                </div>

                <div className="expense-summary-card">
                    <span>Total expenses</span>

                    <strong>
                        {totalCount}
                    </strong>
                </div>

                <div className="expense-summary-card">
                    <span>Top category</span>

                    <strong className="expense-category-summary">
                        {topCategory}
                    </strong>
                </div>

            </div>

            {showForm && (
                <form
                    className="expense-form-card"
                    onSubmit={handleSubmit}
                >
                    <div className="expense-form-heading">
                        <div>
                            <h2>Add expense</h2>

                            <p>
                                Enter a manual expense below.
                            </p>
                        </div>
                    </div>

                    {errorMessage && (
                        <div className="expense-error-message">
                            {errorMessage}
                        </div>
                    )}

                    <div className="expense-form-grid">

                        <div className="expense-field expense-description-field">
                            <label htmlFor="description">
                                Description
                            </label>

                            <input
                                id="description"
                                name="description"
                                type="text"
                                placeholder="Example: Grocery store"
                                value={form.description}
                                onChange={updateForm}
                            />
                        </div>

                        <div className="expense-field">
                            <label htmlFor="amount">
                                Amount
                            </label>

                            <input
                                id="amount"
                                name="amount"
                                type="number"
                                min="0.01"
                                step="0.01"
                                placeholder="0.00"
                                value={form.amount}
                                onChange={updateForm}
                            />
                        </div>

                        <div className="expense-field">
                            <label htmlFor="category">
                                Category
                            </label>

                            <select
                                id="category"
                                name="category"
                                value={form.category}
                                onChange={updateForm}
                            >
                                {categories.map(category => (
                                    <option
                                        key={category}
                                        value={category}
                                    >
                                        {category}
                                    </option>
                                ))}
                            </select>
                        </div>

                        <div className="expense-field">
                            <label htmlFor="date">
                                Date
                            </label>

                            <input
                                id="date"
                                name="date"
                                type="date"
                                max={todayLocalISO()}
                                value={form.date}
                                onChange={updateForm}
                            />
                        </div>

                    </div>

                    <div className="expense-form-actions">
                        <button
                            type="button"
                            className="expense-cancel-button"
                            onClick={() => {
                                setShowForm(false)
                                setErrorMessage('')
                            }}
                        >
                            Cancel
                        </button>

                        <button
                            type="submit"
                            className="expense-save-button"
                            disabled={isSaving}
                        >
                            {isSaving ? 'Saving...' : 'Save Expense'}
                        </button>
                    </div>

                </form>
            )}

            <div className="expense-list-card">

                <div className="expense-list-heading">
                    <div>
                        <h2>Recent expenses</h2>

                        <p>
                            Your manually added and synced expenses
                            will appear here.
                        </p>
                    </div>
                </div>

                {loadError && (
                    <div className="expense-error-message">
                        {loadError}
                    </div>
                )}

                {isLoading ? (
                    <div className="expense-empty-state">
                        <p>Loading expenses...</p>
                    </div>
                ) : expenses.length > 0 ? (
                    <div className="expense-table-wrapper">

                        <table className="expense-table">

                            <thead>
                            <tr>
                                <th>Description</th>
                                <th>Category</th>
                                <th>Date</th>
                                <th>Source</th>
                                <th>Amount</th>
                                <th></th>
                            </tr>
                            </thead>

                            <tbody>
                            {expenses.map(expense => (
                                <tr key={expense.id}>

                                    <td>
                                        <strong>
                                            {expense.description}
                                        </strong>
                                    </td>

                                    <td>
                                            <span className="expense-category-badge">
                                                {expense.category}
                                            </span>
                                    </td>

                                    <td>
                                        {/* already in the date format chosen in Settings */}
                                        {expense.date_display || expense.date}
                                    </td>

                                    <td>
                                        {expense.source_label || expense.source}
                                    </td>

                                    <td className="expense-amount">
                                        -$
                                        {Number(
                                            expense.amount
                                        ).toLocaleString(
                                            'en-US',
                                            {
                                                minimumFractionDigits: 2,
                                                maximumFractionDigits: 2
                                            }
                                        )}
                                    </td>

                                    <td>
                                        {expense.source === 'manual' && (
                                        <button
                                            type="button"
                                            className="expense-delete-button"
                                            onClick={() =>
                                                handleDelete(
                                                    expense.id
                                                )
                                            }
                                        >
                                            Delete
                                        </button>
                                        )}
                                    </td>

                                </tr>
                            ))}
                            </tbody>

                        </table>

                    </div>
                ) : (
                    <div className="expense-empty-state">

                        <div className="expense-empty-icon">
                            $
                        </div>

                        <h3>No expenses yet</h3>

                        <p>
                            Add your first expense to begin tracking
                            your spending.
                        </p>

                    </div>
                )}

            </div>

        </div>
    )
}

export default Expenses