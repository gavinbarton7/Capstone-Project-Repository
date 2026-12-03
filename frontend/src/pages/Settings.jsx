import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
    loadAccounts,
    disconnectPlaid,
    loadSettings,
    saveSetting
} from '../backend'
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

    // Settings and connected accounts come from the backend (saved per person)
    const [settings, setSettings] = useState(defaultSettings)
    const [settingsError, setSettingsError] = useState('')
    const [bankAccounts, setBankAccounts] = useState([])
    const [confirmDisconnect, setConfirmDisconnect] = useState(false)
    const [isDisconnecting, setIsDisconnecting] = useState(false)
    const [disconnectMessage, setDisconnectMessage] = useState('')
    useEffect(() => {
        loadSettings()
            .then(setSettings)
            .catch(error => setSettingsError(error.message))
    }, [])
    useEffect(() => {
        function refreshBankAccounts() {
            loadAccounts()
                .then(setBankAccounts)
                .catch(() => setBankAccounts([]))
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

    // Shows the change right away, saves it, and puts the old value back if saving fails
    async function updateSetting(name, value) {
        const previous = settings[name]
        setSettingsError('')
        setSettings(prev => ({
            ...prev,
            [name]: value
        }))
        try {
            setSettings(await saveSetting(name, value))
        } catch (error) {
            setSettingsError(error.message)
            setSettings(prev => ({
                ...prev,
                [name]: previous
            }))
        }
    }

    // Unhooks Plaid: removes the linked banks and everything that came from Plaid
    async function handleDisconnectPlaid() {
        setIsDisconnecting(true)
        setDisconnectMessage('')

        try {
            await disconnectPlaid()
            setBankAccounts([])
            setConfirmDisconnect(false)
            setDisconnectMessage(
                'Plaid is disconnected. Your bank data has been removed.'
            )
        } catch (error) {
            setDisconnectMessage(error.message)
        } finally {
            setIsDisconnecting(false)
        }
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

                {settingsError && (
                    <div className="settings-error-message">
                        {settingsError}
                    </div>
                )}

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

                        <div className="settings-divider" />

                        <div className="settings-action-row">

                            <div>
                                <strong>
                                    Disconnect Plaid
                                </strong>

                                <p>
                                    Removes the linked banks and
                                    everything pulled from Plaid
                                    (accounts, imported expenses and
                                    investments). Expenses you typed
                                    in yourself are kept.
                                </p>
                            </div>

                            {confirmDisconnect ? (
                                <div className="settings-confirm-buttons">
                                    <button
                                        type="button"
                                        className="settings-logout-button"
                                        onClick={handleDisconnectPlaid}
                                        disabled={isDisconnecting}
                                    >
                                        {isDisconnecting
                                            ? 'Disconnecting...'
                                            : 'Yes, disconnect'}
                                    </button>

                                    <button
                                        type="button"
                                        className="settings-green-button"
                                        onClick={() =>
                                            setConfirmDisconnect(false)
                                        }
                                        disabled={isDisconnecting}
                                    >
                                        Cancel
                                    </button>
                                </div>
                            ) : (
                                <button
                                    type="button"
                                    className="settings-logout-button"
                                    onClick={() => {
                                        setDisconnectMessage('')
                                        setConfirmDisconnect(true)
                                    }}
                                >
                                    Disconnect Plaid
                                </button>
                            )}

                        </div>

                        {disconnectMessage && (
                            <div className="settings-error-message">
                                {disconnectMessage}
                            </div>
                        )}

                    </div>
                )}

            </div>

        </div>
    )
}

export default Settings