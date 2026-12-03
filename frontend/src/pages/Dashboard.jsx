import { useEffect, useState } from 'react'
import { Icon } from '@iconify/react'
import { getAccounts, getBudget, getExpenses, saveBudget as saveBudgetToServer } from '../api'
import { parseISODate, toLocalISODate } from '../dates'

const categorySettings = [
    {
        name: 'Groceries',
        icon: 'mdi:basket-outline'
    },
    {
        name: 'Dining',
        icon: 'mdi:coffee-outline'
    },
    {
        name: 'Rent / Mortgage',
        icon: 'mdi:home-outline'
    },
    {
        name: 'Utilities',
        icon: 'mdi:lightning-bolt-outline'
    },
    {
        name: 'Car',
        icon: 'mdi:car-outline'
    },
    {
        name: 'Credit Card',
        icon: 'mdi:credit-card-outline'
    },
    {
        name: 'Shopping',
        icon: 'mdi:shopping-outline'
    },
    {
        name: 'Entertainment',
        icon: 'mdi:movie-open-outline'
    },
    {
        name: 'Other',
        icon: 'mdi:dots-horizontal-circle-outline'
    }
]

function formatMoney(value) {
    return Number(value || 0).toLocaleString('en-US', {
        style: 'currency',
        currency: 'USD'
    })
}

function Dashboard() {
    const [user, setUser] = useState(null)

    // Loaded from the backend (they used to be read from localStorage)
    const [expenses, setExpenses] = useState([])

    // Checking + savings only: credit card balances are money owed, not assets
    const [bankAccounts, setBankAccounts] = useState([])

    const [budget, setBudget] = useState({})

    const [draftBudget, setDraftBudget] = useState({})

    const [showBudgetEditor, setShowBudgetEditor] =
        useState(false)

    const [budgetError, setBudgetError] = useState('')
    const [isSavingBudget, setIsSavingBudget] = useState(false)
    const [loadError, setLoadError] = useState('')

    useEffect(() => {
        async function loadData() {
            // Six months back is all the page shows (chart + this month)
            const today = new Date()
            const from = toLocalISODate(
                new Date(today.getFullYear(), today.getMonth() - 5, 1)
            )

            const [expenseResult, accountResult, budgetResult] =
                await Promise.allSettled([
                    getExpenses({ from, limit: 500 }),
                    getAccounts(),
                    getBudget()
                ])

            if (expenseResult.status === 'fulfilled') {
                setExpenses(expenseResult.value.expenses || [])
            }

            if (accountResult.status === 'fulfilled') {
                setBankAccounts(
                    (accountResult.value.accounts || []).filter(
                        account => account.kind !== 'credit_card'
                    )
                )
            }

            if (budgetResult.status === 'fulfilled') {
                const plan = budgetResult.value.budget
                setBudget(plan?.exists ? plan.limits || {} : {})
            }

            const failed = [expenseResult, accountResult, budgetResult]
                .find(result => result.status === 'rejected')
            setLoadError(failed ? failed.reason.message : '')
        }

        loadData()
    }, [])

    useEffect(() => {
        async function loadUser() {
            try {
                const response = await fetch('/api/auth/me', {
                    credentials: 'include'
                })

                if (response.ok) {
                    const data = await response.json()

                    setUser(data.user || data)
                }
            } catch (error) {
                console.error(
                    'Unable to load dashboard user:',
                    error
                )
            }
        }

        loadUser()
    }, [])

    const now = new Date()

    const monthName = now.toLocaleDateString('en-US', {
        month: 'long'
    })

    const monthYear = now.toLocaleDateString('en-US', {
        month: 'long',
        year: 'numeric'
    })

    const firstName =
        user?.first_name ||
        user?.firstName ||
        user?.name?.split(' ')[0] ||
        'there'

    const currentExpenses = expenses.filter(expense => {
        const date = new Date(
            `${expense.date}T00:00:00`
        )

        return (
            date.getMonth() === now.getMonth() &&
            date.getFullYear() === now.getFullYear()
        )
    })

    const monthlySpent = currentExpenses.reduce(
        (total, expense) =>
            total + Number(expense.amount || 0),
        0
    )

    const categorySpending = currentExpenses.reduce(
        (totals, expense) => {
            totals[expense.category] =
                (totals[expense.category] || 0) +
                Number(expense.amount || 0)

            return totals
        },
        {}
    )

    const budgetCategories = categorySettings.map(
        category => {
            const limit = Number(
                budget[category.name] || 0
            )

            const spent = Number(
                categorySpending[category.name] || 0
            )

            const percent =
                limit > 0
                    ? Math.min(
                        100,
                        Math.round(
                            (spent / limit) * 100
                        )
                    )
                    : spent > 0
                        ? 100
                        : 0

            return {
                ...category,
                limit,
                spent,
                percent
            }
        }
    )

    const totalBudget = Object.values(budget).reduce(
        (total, value) =>
            total + Number(value || 0),
        0
    )

    const leftToSpend = Math.max(
        totalBudget - monthlySpent,
        0
    )

    const budgetUsed =
        totalBudget > 0
            ? Math.round(
                (monthlySpent / totalBudget) * 100
            )
            : 0

    const remainingPercent =
        totalBudget > 0
            ? Math.max(
                0,
                Math.round(
                    (leftToSpend / totalBudget) * 100
                )
            )
            : 0

    const recentTransactions = [...expenses]
        .sort(
            (a, b) =>
                parseISODate(b.date) - parseISODate(a.date) ||
                b.id - a.id
        )
        .slice(0, 5)

    const spendingMonths = []

    for (let offset = 5; offset >= 0; offset -= 1) {
        const date = new Date(
            now.getFullYear(),
            now.getMonth() - offset,
            1
        )

        const total = expenses
            .filter(expense => {
                const expenseDate = new Date(
                    `${expense.date}T00:00:00`
                )

                return (
                    expenseDate.getMonth() ===
                    date.getMonth() &&
                    expenseDate.getFullYear() ===
                    date.getFullYear()
                )
            })
            .reduce(
                (sum, expense) =>
                    sum +
                    Number(expense.amount || 0),
                0
            )

        spendingMonths.push({
            month: date.toLocaleDateString(
                'en-US',
                {
                    month: 'short'
                }
            ),
            total,
            current: offset === 0
        })
    }

    const largestTotal = Math.max(
        ...spendingMonths.map(item => item.total),
        1
    )

    spendingMonths.forEach(item => {
        item.height =
            item.total > 0
                ? Math.max(
                    12,
                    Math.round(
                        (item.total / largestTotal) *
                        100
                    )
                )
                : 4
    })

    const previousMonthTotal =
        spendingMonths.length >= 2
            ? spendingMonths[
            spendingMonths.length - 2
                ].total
            : 0

    const spendingDifference =
        monthlySpent - previousMonthTotal

    const spendingChange =
        previousMonthTotal > 0
            ? Math.abs(
                Math.round(
                    (spendingDifference /
                        previousMonthTotal) *
                    100
                )
            )
            : 0

    const bankTotal = bankAccounts.reduce(
        (total, account) =>
            total +
            Number(account.current_balance || 0),
        0
    )

    const savingsTotal = bankAccounts
        .filter(
            account =>
                String(
                    account.subtype
                ).toLowerCase() === 'savings'
        )
        .reduce(
            (total, account) =>
                total +
                Number(
                    account.current_balance || 0
                ),
            0
        )

    const otherBankTotal = Math.max(
        bankTotal - savingsTotal,
        0
    )

    function openBudgetEditor() {
        setDraftBudget(budget)
        setBudgetError('')
        setShowBudgetEditor(true)
    }

    async function saveBudget() {
        const cleanedBudget = {}

        categorySettings.forEach(category => {
            cleanedBudget[category.name] = Math.max(
                0,
                Number(
                    draftBudget[category.name] || 0
                )
            )
        })

        setIsSavingBudget(true)
        setBudgetError('')

        try {
            const { budget: plan } = await saveBudgetToServer(cleanedBudget)
            setBudget(plan?.exists ? plan.limits || {} : {})
            setShowBudgetEditor(false)
        } catch (error) {
            setBudgetError(error.message)
        } finally {
            setIsSavingBudget(false)
        }
    }

    function getCategoryIcon(categoryName) {
        return (
            categorySettings.find(
                category =>
                    category.name === categoryName
            )?.icon ||
            'mdi:receipt-text-outline'
        )
    }

    return (
        <div className="dashboard-content">

            <div className="dashboard-heading">

                <div>
                    <h1>
                        A little planning. More possibility.
                    </h1>

                    <p>
                        Your {monthName} finances, all in one
                        place. Welcome back, {firstName}.
                    </p>
                </div>

                <div className="dashboard-actions">

                    <button
                        type="button"
                        className="month-button"
                    >
                        <Icon icon="mdi:calendar-month-outline" />
                        {monthYear}
                    </button>

                    <button
                        type="button"
                        className="btn new-budget-button"
                        onClick={openBudgetEditor}
                    >
                        <Icon icon="mdi:plus" />
                        New budget
                    </button>

                </div>

            </div>

            {loadError && (
                <div className="expense-error-message">
                    {loadError}
                </div>
            )}

            {showBudgetEditor && (
                <section className="dashboard-card budget-editor-card">

                    <div className="section-heading">
                        <div>
                            <h2>Monthly budget</h2>

                            <p className="budget-editor-description">
                                Set a spending limit for each
                                category.
                            </p>
                        </div>
                    </div>

                    <div className="budget-editor-grid">

                        {categorySettings.map(category => (
                            <div
                                className="budget-editor-field"
                                key={category.name}
                            >
                                <label>
                                    {category.name}
                                </label>

                                <input
                                    type="number"
                                    min="0"
                                    step="1"
                                    value={
                                        draftBudget[
                                            category.name
                                            ] || ''
                                    }
                                    placeholder="0"
                                    onChange={event =>
                                        setDraftBudget(
                                            previous => ({
                                                ...previous,
                                                [category.name]:
                                                event.target
                                                    .value
                                            })
                                        )
                                    }
                                />
                            </div>
                        ))}

                    </div>

                    {budgetError && (
                        <div className="expense-error-message">
                            {budgetError}
                        </div>
                    )}

                    <div className="budget-editor-actions">

                        <button
                            type="button"
                            className="expense-cancel-button"
                            onClick={() =>
                                setShowBudgetEditor(false)
                            }
                        >
                            Cancel
                        </button>

                        <button
                            type="button"
                            className="expense-save-button"
                            onClick={saveBudget}
                            disabled={isSavingBudget}
                        >
                            {isSavingBudget ? 'Saving...' : 'Save budget'}
                        </button>

                    </div>

                </section>
            )}

            <div className="dashboard-top-row">

                <div className="dashboard-card total-assets-card">

                    <div className="card-top-line">
                        <span>
                            Total connected bank assets
                        </span>

                        <span>USD</span>
                    </div>

                    <div className="total-assets-value">

                        <h2>
                            {formatMoney(bankTotal)}
                        </h2>

                        {bankAccounts.length > 0 && (
                            <span className="positive-change">
                                Plaid Sandbox
                            </span>
                        )}

                    </div>

                    <hr />

                    <div className="asset-details">

                        <div>
                            <small>
                                Bank accounts
                            </small>

                            <strong>
                                {formatMoney(
                                    otherBankTotal
                                )}
                            </strong>
                        </div>

                        <div>
                            <small>
                                Savings
                            </small>

                            <strong>
                                {formatMoney(
                                    savingsTotal
                                )}
                            </strong>
                        </div>

                        <div>
                            <small>
                                Connected accounts
                            </small>

                            <strong>
                                {bankAccounts.length}
                            </strong>
                        </div>

                    </div>

                </div>

            </div>

            <div className="dashboard-grid">

                <section className="dashboard-card budget-plan-card">

                    <div className="section-heading">

                        <h2>
                            Expense budget plans
                        </h2>

                        <button
                            type="button"
                            className="text-button"
                            onClick={openBudgetEditor}
                        >
                            Manage plans
                            <Icon icon="mdi:arrow-top-right" />
                        </button>

                    </div>

                    <div className="budget-summary">

                        <div>
                            <small>
                                Monthly spending
                            </small>

                            <div>
                                <strong>
                                    {formatMoney(
                                        monthlySpent
                                    )}
                                </strong>

                                <span>
                                    {' / '}
                                    {formatMoney(
                                        totalBudget
                                    )}
                                </span>
                            </div>
                        </div>

                        <div className="left-to-spend">
                            <small>
                                Left to spend
                            </small>

                            <strong>
                                {formatMoney(
                                    leftToSpend
                                )}
                            </strong>
                        </div>

                    </div>

                    {totalBudget > 0 ? (
                        <div className="budget-category-grid">

                            {budgetCategories
                                .filter(
                                    category =>
                                        category.limit > 0 ||
                                        category.spent > 0
                                )
                                .map(category => (
                                    <div
                                        className="budget-category"
                                        key={
                                            category.name
                                        }
                                    >

                                        <div className="budget-category-info">

                                            <div className="category-icon">
                                                <Icon
                                                    icon={
                                                        category.icon
                                                    }
                                                />
                                            </div>

                                            <div>
                                                <strong>
                                                    {
                                                        category.name
                                                    }
                                                </strong>

                                                <small>
                                                    {formatMoney(
                                                        category.spent
                                                    )}
                                                    {' of '}
                                                    {formatMoney(
                                                        category.limit
                                                    )}
                                                </small>
                                            </div>

                                            <span className="category-percent">
                                                {
                                                    category.percent
                                                }
                                                %
                                            </span>

                                        </div>

                                        <div className="progress-track">
                                            <div
                                                className="progress-fill"
                                                style={{
                                                    width: `${category.percent}%`
                                                }}
                                            />
                                        </div>

                                    </div>
                                ))}

                        </div>
                    ) : (
                        <div className="dashboard-budget-empty">
                            No monthly budget has been created
                            yet. Select{' '}
                            <strong>
                                New budget
                            </strong>{' '}
                            to create one.
                        </div>
                    )}

                    <div className="budget-message">

                        <Icon
                            icon={
                                totalBudget === 0
                                    ? 'mdi:information-outline'
                                    : monthlySpent <=
                                    totalBudget
                                        ? 'mdi:check-circle-outline'
                                        : 'mdi:alert-circle-outline'
                            }
                        />

                        {totalBudget === 0
                            ? 'Create a monthly budget to start tracking your limits.'
                            : monthlySpent <= totalBudget
                                ? `${budgetUsed}% of your monthly budget used.`
                                : `You are ${formatMoney(
                                    monthlySpent -
                                    totalBudget
                                )} over your monthly budget.`}

                    </div>

                </section>

                <section className="dashboard-card spending-card">

                    <div className="section-heading">

                        <h2>
                            Monthly spending
                        </h2>

                        <button
                            type="button"
                            className="text-button"
                        >
                            Last 6 months
                            <Icon icon="mdi:arrow-top-right" />
                        </button>

                    </div>

                    <div className="spending-summary">

                        <div>
                            <strong>
                                {formatMoney(
                                    monthlySpent
                                )}
                            </strong>

                            <small>
                                {monthYear}
                            </small>
                        </div>

                        <div className="spending-change">

                            {previousMonthTotal > 0 ? (
                                <>
                                    <strong>
                                        {spendingDifference <= 0
                                            ? '↘'
                                            : '↗'}{' '}
                                        {spendingChange}%
                                    </strong>

                                    <small>
                                        vs. last month
                                    </small>
                                </>
                            ) : (
                                <>
                                    <strong>—</strong>

                                    <small>
                                        No previous data
                                    </small>
                                </>
                            )}

                        </div>

                    </div>

                    <div className="spending-chart">

                        {spendingMonths.map(
                            (item, index) => (
                                <div
                                    className="chart-column"
                                    key={`${item.month}-${index}`}
                                >

                                    <div className="chart-bar-area">
                                        <div
                                            className={
                                                item.current
                                                    ? 'chart-bar current'
                                                    : 'chart-bar'
                                            }
                                            style={{
                                                height: `${item.height}%`
                                            }}
                                        />
                                    </div>

                                    <span
                                        className={
                                            item.current
                                                ? 'current-month'
                                                : ''
                                        }
                                    >
                                        {item.month}
                                    </span>

                                </div>
                            )
                        )}

                    </div>

                    <div className="spending-note">

                        <Icon icon="mdi:auto-awesome" />

                        {previousMonthTotal === 0
                            ? 'Add expenses over time to build your monthly spending history.'
                            : spendingDifference <= 0
                                ? `${formatMoney(
                                    Math.abs(
                                        spendingDifference
                                    )
                                )} less spent than last month.`
                                : `${formatMoney(
                                    spendingDifference
                                )} more spent than last month.`}

                    </div>

                </section>

                <section className="dashboard-card transactions-card">

                    <div className="section-heading">

                        <h2>
                            Recent transactions
                        </h2>

                        <button
                            type="button"
                            className="text-button"
                            onClick={() => {
                                window.location.href =
                                    '/expenses'
                            }}
                        >
                            View all
                            <Icon icon="mdi:arrow-top-right" />
                        </button>

                    </div>

                    <div className="transaction-list">

                        {recentTransactions.length > 0 ? (
                            recentTransactions.map(
                                transaction => (
                                    <div
                                        className="transaction-row"
                                        key={
                                            transaction.id
                                        }
                                    >

                                        <div className="transaction-main">

                                            <div className="transaction-icon">
                                                <Icon
                                                    icon={getCategoryIcon(
                                                        transaction.category
                                                    )}
                                                />
                                            </div>

                                            <div>
                                                <strong>
                                                    {
                                                        transaction.description
                                                    }
                                                </strong>

                                                <small>
                                                    {
                                                        transaction.category
                                                    }
                                                </small>
                                            </div>

                                        </div>

                                        <span className="transaction-date">
                                            {parseISODate(
                                                transaction.date
                                            ).toLocaleDateString(
                                                'en-US',
                                                {
                                                    month: 'short',
                                                    day: 'numeric'
                                                }
                                            )}
                                        </span>

                                        <strong className="transaction-amount">
                                            -
                                            {formatMoney(
                                                transaction.amount
                                            )}
                                        </strong>

                                    </div>
                                )
                            )
                        ) : (
                            <div className="dashboard-budget-empty">
                                No expenses have been
                                recorded yet.
                            </div>
                        )}

                    </div>

                </section>

                <section className="dashboard-card savings-card">

                    <div className="section-heading">

                        <h2>
                            A cushion for what&apos;s next
                        </h2>

                        <button
                            type="button"
                            className="text-button"
                            onClick={openBudgetEditor}
                        >
                            Manage budget
                            <Icon icon="mdi:arrow-top-right" />
                        </button>

                    </div>

                    <div className="savings-title">

                        <div className="savings-icon">
                            <Icon icon="mdi:shield-check-outline" />
                        </div>

                        <div>
                            <strong>
                                Monthly budget remaining
                            </strong>

                            <small>
                                Room left in this month&apos;s
                                spending plan.
                            </small>
                        </div>

                    </div>

                    <div className="savings-progress-heading">

                        <div>
                            <strong>
                                {formatMoney(
                                    leftToSpend
                                )}
                            </strong>

                            <span>
                                {' / '}
                                {formatMoney(
                                    totalBudget
                                )}
                            </span>
                        </div>

                        <span>
                            {remainingPercent}%
                        </span>

                    </div>

                    <div className="savings-progress">

                        <div
                            className="savings-progress-fill"
                            style={{
                                width: `${remainingPercent}%`
                            }}
                        />

                    </div>

                    <p className="savings-note">

                        {totalBudget === 0
                            ? 'Create a monthly budget to begin tracking your remaining spending room.'
                            : leftToSpend > 0
                                ? `${formatMoney(
                                    leftToSpend
                                )} remains in your budget this month.`
                                : 'Your monthly budget has been fully used.'}

                    </p>

                </section>

            </div>

            <div className="dashboard-footer">

                <span>
                    Updated{' '}
                    {now.toLocaleDateString('en-US')}
                    {' · '}
                    All amounts in USD
                </span>

                <span>
                    <Icon icon="mdi:lock-outline" />
                    Your money. Your peace of mind.
                </span>

            </div>

        </div>
    )
}

export default Dashboard