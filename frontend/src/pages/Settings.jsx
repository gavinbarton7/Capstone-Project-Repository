import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'

const defaultSettings = {
    language: 'English (US)',
    dateFormat: 'MM/DD/YYYY',
    weekStartsOn: 'Sunday',
    emailNotifications: true,
    budgetAlerts: true
}

function Settings() {
    const navigate = useNavigate()

    const [activeTab, setActiveTab] = useState('general')
    const [logoutError, setLogoutError] = useState('')
    const [isLoggingOut, setIsLoggingOut] = useState(false)

    const [settings, setSettings] = useState(() => {
        try {
            const saved =
                localStorage.getItem('money-settings')

            return saved
                ? {
                    ...defaultSettings,
                    ...JSON.parse(saved)
                }
                : defaultSettings
        } catch {
            return defaultSettings
        }
    })

    const [bankAccounts, setBankAccounts] = useState(() => {
        try {
            const saved =
                localStorage.getItem('money-bank-accounts')

            return saved
                ? JSON.parse(saved)
                : []
        } catch {
            return []
        }
    })

    useEffect(() => {
        localStorage.setItem(
            'money-settings',
            JSON.stringify(settings)
        )
    }, [settings])

    useEffect(() => {
        function refreshBankAccounts() {
            try {
                const saved =
                    localStorage.getItem(
                        'money-bank-accounts'
                    )

                setBankAccounts(
                    saved
                        ? JSON.parse(saved)
                        : []
                )
            } catch {
                setBankAccounts([])
            }
        }

        refreshBankAccounts()

        window.addEventListener(
            'focus',
            refreshBankAccounts
        )

        return () => {
            window.removeEventListener(
                'focus',
                refreshBankAccounts
            )
        }
    }, [])

    function updateSetting(name, value) {
        setSettings(prev => ({
            ...prev,
            [name]: value
        }))
    }

    async function handleLogout() {
        setLogoutError('')
        setIsLoggingOut(true)

        try {
            const response = await fetch(
                '/api/auth/logout',
                {
                    method: 'POST',
                    credentials: 'include'
                }
            )

            if (response.ok) {
                navigate('/login')
            } else {
                setLogoutError(
                    'Unable to log out. Please try again.'
                )
            }
        } catch (error) {
            console.error(
                'Unable to log out:',
                error
            )

            setLogoutError(
                'Unable to log out. Please try again.'
            )
        } finally {
            setIsLoggingOut(false)
        }
    }

    const totalBankBalance =
        bankAccounts.reduce(
            (total, account) =>
                total +
                Number(
                    account.current_balance || 0
                ),
            0
        )

    return (
        <div className="settings-page">

            <div className="settings-banner">
                <div className="settings-banner-top" />

                <div className="settings-banner-content">
                    <div>
                        <h1>Settings</h1>

                        <p>
                            Manage your preferences,
                            notifications, and connected accounts.
                        </p>
                    </div>
                </div>
            </div>

            <div className="settings-content">

                <div className="settings-tabs">

                    <button
                        type="button"
                        className={
                            activeTab === 'general'
                                ? 'active'
                                : ''
                        }
                        onClick={() =>
                            setActiveTab('general')
                        }
                    >
                        General
                    </button>

                    <button
                        type="button"
                        className={
                            activeTab === 'notifications'
                                ? 'active'
                                : ''
                        }
                        onClick={() =>
                            setActiveTab(
                                'notifications'
                            )
                        }
                    >
                        Notifications
                    </button>

                    <button
                        type="button"
                        className={
                            activeTab === 'bank'
                                ? 'active'
                                : ''
                        }
                        onClick={() =>
                            setActiveTab('bank')
                        }
                    >
                        Connected bank
                    </button>

                </div>

                {activeTab === 'general' && (
                    <div className="settings-card">

                        <div className="settings-card-heading">
                            <h2>Preferences</h2>

                            <p>
                                Choose how information appears
                                across Cache Money.
                            </p>
                        </div>

                        <div className="settings-form-grid">

                            <div className="settings-field">
                                <label htmlFor="language">
                                    Language
                                </label>

                                <select
                                    id="language"
                                    value={
                                        settings.language
                                    }
                                    onChange={event =>
                                        updateSetting(
                                            'language',
                                            event.target.value
                                        )
                                    }
                                >
                                    <option>
                                        English (US)
                                    </option>

                                    <option>
                                        English (UK)
                                    </option>
                                </select>
                            </div>

                            <div className="settings-field">
                                <label htmlFor="dateFormat">
                                    Date format
                                </label>

                                <select
                                    id="dateFormat"
                                    value={
                                        settings.dateFormat
                                    }
                                    onChange={event =>
                                        updateSetting(
                                            'dateFormat',
                                            event.target.value
                                        )
                                    }
                                >
                                    <option>
                                        MM/DD/YYYY
                                    </option>

                                    <option>
                                        DD/MM/YYYY
                                    </option>

                                    <option>
                                        YYYY-MM-DD
                                    </option>
                                </select>
                            </div>

                            <div className="settings-field">
                                <label htmlFor="weekStartsOn">
                                    Week starts on
                                </label>

                                <select
                                    id="weekStartsOn"
                                    value={
                                        settings.weekStartsOn
                                    }
                                    onChange={event =>
                                        updateSetting(
                                            'weekStartsOn',
                                            event.target.value
                                        )
                                    }
                                >
                                    <option>
                                        Sunday
                                    </option>

                                    <option>
                                        Monday
                                    </option>
                                </select>
                            </div>

                        </div>

                        <div className="settings-divider" />

                        <div className="settings-card-heading">
                            <h2>Account</h2>

                            <p>
                                Manage your current session.
                            </p>
                        </div>

                        <div className="settings-action-row">

                            <div>
                                <strong>
                                    Log out
                                </strong>

                                <p>
                                    Sign out of your Cache Money
                                    account on this device.
                                </p>
                            </div>

                            <button
                                type="button"
                                className="settings-logout-button"
                                onClick={handleLogout}
                                disabled={isLoggingOut}
                            >
                                {isLoggingOut
                                    ? 'Logging out...'
                                    : 'Log out'}
                            </button>

                        </div>

                        {logoutError && (
                            <div className="settings-error-message">
                                {logoutError}
                            </div>
                        )}

                    </div>
                )}

                {activeTab === 'notifications' && (
                    <div className="settings-card">

                        <div className="settings-card-heading">
                            <h2>Notifications</h2>

                            <p>
                                Choose which alerts you want to
                                receive.
                            </p>
                        </div>

                        <div className="settings-toggle-list">

                            <div className="settings-toggle-row">

                                <div>
                                    <strong>
                                        Email notifications
                                    </strong>

                                    <p>
                                        Receive important account
                                        updates by email.
                                    </p>
                                </div>

                                <label className="settings-switch">

                                    <input
                                        type="checkbox"
                                        checked={
                                            settings.emailNotifications
                                        }
                                        onChange={event =>
                                            updateSetting(
                                                'emailNotifications',
                                                event.target.checked
                                            )
                                        }
                                    />

                                    <span className="settings-slider" />

                                </label>

                            </div>

                            <div className="settings-toggle-row">

                                <div>
                                    <strong>
                                        Budget alerts
                                    </strong>

                                    <p>
                                        Get notified when your
                                        spending approaches a
                                        budget limit.
                                    </p>
                                </div>

                                <label className="settings-switch">

                                    <input
                                        type="checkbox"
                                        checked={
                                            settings.budgetAlerts
                                        }
                                        onChange={event =>
                                            updateSetting(
                                                'budgetAlerts',
                                                event.target.checked
                                            )
                                        }
                                    />

                                    <span className="settings-slider" />

                                </label>

                            </div>

                        </div>

                        <div className="settings-saved-note">
                            Notification preferences save
                            automatically on this device.
                        </div>

                    </div>
                )}

                {activeTab === 'bank' && (
                    <div className="settings-card">

                        <div className="settings-card-heading">
                            <h2>Connected bank</h2>

                            <p>
                                View and manage the financial
                                accounts connected through Plaid.
                            </p>
                        </div>

                        {bankAccounts.length > 0 ? (
                            <>
                                <div className="settings-bank-summary">

                                    <div>
                                        <span>
                                            Connected accounts
                                        </span>

                                        <strong>
                                            {
                                                bankAccounts.length
                                            }
                                        </strong>
                                    </div>

                                    <div>
                                        <span>
                                            Total bank balance
                                        </span>

                                        <strong>
                                            $
                                            {totalBankBalance.toLocaleString(
                                                'en-US',
                                                {
                                                    minimumFractionDigits: 2,
                                                    maximumFractionDigits: 2
                                                }
                                            )}
                                        </strong>
                                    </div>

                                </div>

                                <div className="settings-account-list">

                                    {bankAccounts.map(
                                        (account, index) => (
                                            <div
                                                className="settings-bank-row"
                                                key={
                                                    account.account_id ||
                                                    index
                                                }
                                            >

                                                <div className="settings-bank-icon">
                                                    $
                                                </div>

                                                <div className="settings-bank-info">

                                                    <strong>
                                                        {account.name ||
                                                            'Bank account'}
                                                    </strong>

                                                    <span>
                                                        {account.subtype ||
                                                            account.type ||
                                                            'Account'}

                                                        {account.mask
                                                            ? ` · •••• ${account.mask}`
                                                            : ''}
                                                    </span>

                                                </div>

                                                <strong className="settings-bank-balance">
                                                    $
                                                    {Number(
                                                        account.current_balance ||
                                                        0
                                                    ).toLocaleString(
                                                        'en-US',
                                                        {
                                                            minimumFractionDigits: 2,
                                                            maximumFractionDigits: 2
                                                        }
                                                    )}
                                                </strong>

                                            </div>
                                        )
                                    )}

                                </div>
                            </>
                        ) : (
                            <div className="settings-bank-empty">

                                <div className="settings-bank-empty-icon">
                                    $
                                </div>

                                <h3>
                                    No connected accounts
                                </h3>

                                <p>
                                    Connect a Plaid Sandbox account
                                    to begin viewing bank
                                    information.
                                </p>

                            </div>
                        )}

                        <div className="settings-divider" />

                        <div className="settings-action-row">

                            <div>
                                <strong>
                                    Bank accounts
                                </strong>

                                <p>
                                    Connect additional accounts or
                                    review your current Plaid
                                    Sandbox connection.
                                </p>
                            </div>

                            <button
                                type="button"
                                className="settings-green-button"
                                onClick={() =>
                                    navigate('/accounts')
                                }
                            >
                                Manage accounts
                            </button>

                        </div>

                    </div>
                )}

            </div>

        </div>
    )
}

export default Settings