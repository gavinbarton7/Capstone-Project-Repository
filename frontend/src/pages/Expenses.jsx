import { useState } from 'react'

function Expenses() {
    const [expenses, setExpenses] = useState(() => {
        try {
            const savedExpenses = localStorage.getItem('money-expenses')
            return savedExpenses ? JSON.parse(savedExpenses) : []
        } catch {
            return []
        }
    })

    const [showForm, setShowForm] = useState(false)
    const [errorMessage, setErrorMessage] = useState('')

    const [form, setForm] = useState({
        description: '',
        amount: '',
        category: 'Groceries',
        date: new Date().toISOString().split('T')[0]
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

    function updateForm(event) {
        const { name, value } = event.target

        setForm(prev => ({
            ...prev,
            [name]: value
        }))
    }

    function saveExpenses(updatedExpenses) {
        setExpenses(updatedExpenses)

        localStorage.setItem(
            'money-expenses',
            JSON.stringify(updatedExpenses)
        )
    }

    function handleSubmit(event) {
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

        const newExpense = {
            id: Date.now(),
            description: form.description.trim(),
            amount,
            category: form.category,
            date: form.date,
            source: 'Manual'
        }

        const updatedExpenses = [
            newExpense,
            ...expenses
        ]

        saveExpenses(updatedExpenses)

        setForm({
            description: '',
            amount: '',
            category: 'Groceries',
            date: new Date().toISOString().split('T')[0]
        })

        setErrorMessage('')
        setShowForm(false)
    }

    function handleDelete(id) {
        const updatedExpenses = expenses.filter(
            expense => expense.id !== id
        )

        saveExpenses(updatedExpenses)
    }

    const totalSpent = expenses.reduce(
        (total, expense) =>
            total + Number(expense.amount || 0),
        0
    )

    const categoryTotals = expenses.reduce(
        (totals, expense) => {
            totals[expense.category] =
                (totals[expense.category] || 0) +
                Number(expense.amount || 0)

            return totals
        },
        {}
    )

    const topCategory =
        Object.entries(categoryTotals).sort(
            (a, b) => b[1] - a[1]
        )[0]?.[0] || 'None'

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
                        {expenses.length}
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
                        >
                            Save Expense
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

                {expenses.length > 0 ? (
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
                                        {new Date(
                                            `${expense.date}T00:00:00`
                                        ).toLocaleDateString()}
                                    </td>

                                    <td>
                                        {expense.source}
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