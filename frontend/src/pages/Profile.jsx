import { useEffect, useRef, useState } from 'react'

import { getProfile, updateProfile, PROFILE_UPDATED_EVENT } from '../api'

const EMPTY_PROFILE = {
    first_name: '',
    last_name: '',
    email: '',
    phone: '',
    birthday: '',
    street: '',
    city: '',
    state: '',
    zip: '',
    photo: null
}

// Photos are shrunk to this size (in pixels) before saving.
const PHOTO_SIZE = 256

// Read an image file and return a small, square JPEG as a data: URL.
function resizePhoto(file) {
    return new Promise((resolve, reject) => {
        const url = URL.createObjectURL(file)
        const image = new Image()

        image.onload = () => {
            // Crop the largest centred square, then scale it down.
            const side = Math.min(image.width, image.height)
            const canvas = document.createElement('canvas')
            canvas.width = PHOTO_SIZE
            canvas.height = PHOTO_SIZE
            canvas.getContext('2d').drawImage(
                image,
                (image.width - side) / 2,
                (image.height - side) / 2,
                side,
                side,
                0,
                0,
                PHOTO_SIZE,
                PHOTO_SIZE
            )
            URL.revokeObjectURL(url)
            resolve(canvas.toDataURL('image/jpeg', 0.85))
        }

        image.onerror = () => {
            URL.revokeObjectURL(url)
            reject(new Error('That file is not an image we can read.'))
        }

        image.src = url
    })
}

// "2026-11-12 18:30:00" -> "November 2026"
function formatMemberSince(timestamp) {
    if (!timestamp) {
        return ''
    }

    const parsed = new Date(timestamp.replace(' ', 'T') + 'Z')

    return parsed.toLocaleDateString('en-US', {
        month: 'long',
        year: 'numeric'
    })
}

function Profile() {
    const fileInputRef = useRef(null)

    // The profile as last saved on the server; Cancel goes back to this.
    const [savedProfile, setSavedProfile] = useState(EMPTY_PROFILE)
    const [form, setForm] = useState(EMPTY_PROFILE)
    const [memberSince, setMemberSince] = useState('')

    const [isLoading, setIsLoading] = useState(true)
    const [isSaving, setIsSaving] = useState(false)
    const [savedMessage, setSavedMessage] = useState('')
    const [errorMessage, setErrorMessage] = useState('')

    useEffect(() => {
        async function loadProfile() {
            try {
                const { profile } = await getProfile()
                const values = { ...EMPTY_PROFILE, ...profile }

                setSavedProfile(values)
                setForm(values)
                setMemberSince(formatMemberSince(profile.member_since))
            } catch (error) {
                setErrorMessage(error.message)
            } finally {
                setIsLoading(false)
            }
        }

        loadProfile()
    }, [])

    const hasChanges = Object.keys(EMPTY_PROFILE).some(
        key => (form[key] ?? '') !== (savedProfile[key] ?? '')
    )

    function updateField(name, value) {
        setForm(prev => ({
            ...prev,
            [name]: value
        }))

        setSavedMessage('')
        setErrorMessage('')
    }

    function handleChange(event) {
        updateField(event.target.name, event.target.value)
    }

    function handleCancel() {
        setForm(savedProfile)
        setSavedMessage('')
        setErrorMessage('')
    }

    async function handleSave(event) {
        event.preventDefault()

        setIsSaving(true)
        setSavedMessage('')
        setErrorMessage('')

        try {
            const payload = {}

            for (const key of Object.keys(EMPTY_PROFILE)) {
                payload[key] = form[key]
            }

            const { profile } = await updateProfile(payload)
            const values = { ...EMPTY_PROFILE, ...profile }

            setSavedProfile(values)
            setForm(values)
            setSavedMessage('Profile saved')

            window.dispatchEvent(
                new CustomEvent(PROFILE_UPDATED_EVENT, { detail: profile })
            )
        } catch (error) {
            setErrorMessage(error.message)
        } finally {
            setIsSaving(false)
        }
    }

    async function handlePhotoChange(event) {
        const file = event.target.files[0]

        // Let the same file be picked again later.
        event.target.value = ''

        if (!file) {
            return
        }

        try {
            updateField('photo', await resizePhoto(file))
        } catch (error) {
            setErrorMessage(error.message)
        }

        const reader = new FileReader()

        reader.onload = () => {
            setPhoto(reader.result)

            localStorage.setItem(
                'money-profile-photo',
                reader.result
            )

            window.dispatchEvent(
                new Event('profile-updated')
            )
        }

        reader.readAsDataURL(file)
    }

    const initials =
        `${form.first_name?.[0] || ''}${form.last_name?.[0] || ''}`.toUpperCase() ||
        'U'

    const fullName =
        `${form.first_name} ${form.last_name}`.trim() ||
        form.email ||
        'User'

    if (isLoading) {
        return <div className="profile-page">Loading profile...</div>
    }

    return (
        <div className="profile-page">

            <div className="profile-banner">
                <div className="profile-banner-top" />

                <div className="profile-banner-content">

                    <div className="profile-large-avatar">
                        {form.photo ? (
                            <img src={form.photo} alt="Profile" />
                        ) : (
                            initials
                        )}
                    </div>

                    <div className="profile-banner-info">
                        <h1>{fullName}</h1>

                        <div className="profile-meta">
                            <span className="owner-badge">Owner</span>
                            <span>
                                Personal account
                                {memberSince && ` · Member since ${memberSince}`}
                            </span>
                        </div>
                    </div>

                    <div className="profile-photo-actions">

                        {form.photo && (
                            <button
                                type="button"
                                className="remove-photo-button"
                                onClick={() => updateField('photo', null)}
                            >
                                Remove photo
                            </button>
                        )}

                        <button
                            type="button"
                            className="change-photo-button"
                            onClick={() => fileInputRef.current?.click()}
                        >
                            Change photo
                        </button>

                    </div>

                    <input
                        ref={fileInputRef}
                        type="file"
                        accept="image/*"
                        hidden
                        onChange={handlePhotoChange}
                    />

                </div>
            </div>

            <form
                className="profile-details-card"
                onSubmit={handleSave}
            >

                <div className="profile-section-heading">
                    <h2>Personal details</h2>

                    <p>
                        Used on statements and for verifying your
                        identity.
                    </p>
                </div>

                <div className="profile-form-grid">

                    <div className="profile-field">
                        <label htmlFor="profile-first-name">First name</label>
                        <input
                            id="profile-first-name"
                            name="first_name"
                            value={form.first_name}
                            onChange={handleChange}
                            maxLength={100}
                            required
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="profile-last-name">Last name</label>
                        <input
                            id="profile-last-name"
                            name="last_name"
                            value={form.last_name}
                            onChange={handleChange}
                            maxLength={100}
                            required
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="profile-email">Email</label>
                        <input
                            id="profile-email"
                            name="email"
                            type="email"
                            value={form.email}
                            onChange={handleChange}
                            maxLength={254}
                            required
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="profile-phone">Phone</label>
                        <input
                            id="profile-phone"
                            name="phone"
                            type="tel"
                            placeholder="(000) 000-0000"
                            value={form.phone}
                            onChange={handleChange}
                            maxLength={30}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="profile-birthday">Birthday</label>
                        <input
                            id="profile-birthday"
                            name="birthday"
                            type="date"
                            value={form.birthday}
                            onChange={handleChange}
                            min="1900-01-01"
                            max={new Date().toISOString().slice(0, 10)}
                        />
                    </div>

                </div>

                <div className="profile-divider" />

                <div className="profile-section-heading">
                    <h2>Address</h2>
                </div>

                <div className="profile-field profile-full-width">
                    <label htmlFor="profile-street">Street address</label>
                    <input
                        id="profile-street"
                        name="street"
                        placeholder="Street and number"
                        value={form.street}
                        onChange={handleChange}
                        maxLength={200}
                    />
                </div>

                <div className="profile-form-grid">

                    <div className="profile-field">
                        <label htmlFor="profile-city">City</label>
                        <input
                            id="profile-city"
                            name="city"
                            placeholder="City"
                            value={form.city}
                            onChange={handleChange}
                            maxLength={100}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="profile-state">State</label>
                        <input
                            id="profile-state"
                            name="state"
                            placeholder="State"
                            value={form.state}
                            onChange={handleChange}
                            maxLength={100}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="profile-zip">ZIP code</label>
                        <input
                            id="profile-zip"
                            name="zip"
                            placeholder="00000"
                            value={form.zip}
                            onChange={handleChange}
                            maxLength={20}
                        />
                    </div>

                </div>

                <div className="profile-actions">

                    {errorMessage && (
                        <span className="profile-error-message" role="alert">
                            {errorMessage}
                        </span>
                    )}

                    {!errorMessage && savedMessage && (
                        <span className="profile-saved-message" role="status">
                            {savedMessage}
                        </span>
                    )}

                    {!errorMessage && !savedMessage && hasChanges && (
                        <span className="profile-unsaved-message">
                            Unsaved changes
                        </span>
                    )}

                    <button
                        type="button"
                        className="profile-cancel-button"
                        onClick={handleCancel}
                        disabled={!hasChanges || isSaving}
                    >
                        Cancel
                    </button>

                    <button
                        type="submit"
                        className="profile-save-button"
                        disabled={!hasChanges || isSaving}
                    >
                        {isSaving ? 'Saving...' : 'Save profile'}
                    </button>

                </div>

            </form>

        </div>
    )
}

export default Profile
