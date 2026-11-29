import { useEffect, useRef, useState } from 'react'

function Profile() {
    const fileInputRef = useRef(null)

    const [user, setUser] = useState(null)
    const [photo, setPhoto] = useState(null)
    const [savedMessage, setSavedMessage] = useState('')

    const [form, setForm] = useState({
        firstName: '',
        lastName: '',
        email: '',
        phone: '',
        birthday: '',
        street: '',
        city: '',
        state: '',
        zip: ''
    })

    useEffect(() => {
        async function loadUser() {
            try {
                const savedPhoto =
                    localStorage.getItem('money-profile-photo')

                if (savedPhoto) {
                    setPhoto(savedPhoto)
                }

                const response = await fetch('/api/auth/me', {
                    credentials: 'include'
                })

                if (response.ok) {
                    const data = await response.json()
                    const currentUser = data.user || data

                    setUser(currentUser)

                    let savedProfile = {}

                    try {
                        const storedProfile =
                            localStorage.getItem('money-profile')

                        savedProfile = storedProfile
                            ? JSON.parse(storedProfile)
                            : {}
                    } catch {
                        savedProfile = {}
                    }

                    setForm({
                        firstName:
                            savedProfile.firstName ||
                            currentUser.first_name ||
                            currentUser.firstName ||
                            '',
                        lastName:
                            savedProfile.lastName ||
                            currentUser.last_name ||
                            currentUser.lastName ||
                            '',
                        email:
                            currentUser.email ||
                            savedProfile.email ||
                            '',
                        phone:
                            savedProfile.phone || '',
                        birthday:
                            savedProfile.birthday || '',
                        street:
                            savedProfile.street || '',
                        city:
                            savedProfile.city || '',
                        state:
                            savedProfile.state || '',
                        zip:
                            savedProfile.zip || ''
                    })
                }
            } catch (error) {
                console.error(
                    'Unable to load profile:',
                    error
                )
            }
        }

        loadUser()
    }, [])

    function handleChange(event) {
        const { name, value } = event.target

        setForm(prev => ({
            ...prev,
            [name]: value
        }))

        setSavedMessage('')
    }

    function handleCancel() {
        try {
            const storedProfile =
                localStorage.getItem('money-profile')

            const savedProfile = storedProfile
                ? JSON.parse(storedProfile)
                : {}

            setForm({
                firstName:
                    savedProfile.firstName ||
                    user?.first_name ||
                    user?.firstName ||
                    '',
                lastName:
                    savedProfile.lastName ||
                    user?.last_name ||
                    user?.lastName ||
                    '',
                email:
                    user?.email ||
                    savedProfile.email ||
                    '',
                phone:
                    savedProfile.phone || '',
                birthday:
                    savedProfile.birthday || '',
                street:
                    savedProfile.street || '',
                city:
                    savedProfile.city || '',
                state:
                    savedProfile.state || '',
                zip:
                    savedProfile.zip || ''
            })
        } catch {
            console.error('Unable to restore saved profile.')
        }

        setSavedMessage('')
    }

    function handleSave(event) {
        event.preventDefault()

        const cleanedForm = {
            firstName: form.firstName.trim(),
            lastName: form.lastName.trim(),
            email: form.email.trim(),
            phone: form.phone.trim(),
            birthday: form.birthday,
            street: form.street.trim(),
            city: form.city.trim(),
            state: form.state.trim(),
            zip: form.zip.trim()
        }

        localStorage.setItem(
            'money-profile',
            JSON.stringify(cleanedForm)
        )

        setForm(cleanedForm)
        setSavedMessage('Profile saved')

        window.dispatchEvent(
            new Event('profile-updated')
        )
    }

    function handlePhotoChange(event) {
        const file = event.target.files[0]

        if (!file) {
            return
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
        `${form.firstName?.[0] || ''}${form.lastName?.[0] || ''}`
            .toUpperCase() || 'U'

    const fullName =
        `${form.firstName} ${form.lastName}`.trim() ||
        form.email ||
        'User'

    return (
        <div className="profile-page">

            <div className="profile-banner">
                <div className="profile-banner-top" />

                <div className="profile-banner-content">

                    <div className="profile-large-avatar">
                        {photo ? (
                            <img
                                src={photo}
                                alt="Profile"
                            />
                        ) : (
                            initials
                        )}
                    </div>

                    <div className="profile-banner-info">
                        <h1>{fullName}</h1>

                        <div className="profile-meta">
                            <span className="owner-badge">
                                Owner
                            </span>

                            <span>
                                Personal account · Member since
                                November 2026
                            </span>
                        </div>
                    </div>

                    <button
                        type="button"
                        className="change-photo-button"
                        onClick={() =>
                            fileInputRef.current?.click()
                        }
                    >
                        Change photo
                    </button>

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
                        <label htmlFor="firstName">
                            First name
                        </label>

                        <input
                            id="firstName"
                            name="firstName"
                            value={form.firstName}
                            onChange={handleChange}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="lastName">
                            Last name
                        </label>

                        <input
                            id="lastName"
                            name="lastName"
                            value={form.lastName}
                            onChange={handleChange}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="email">
                            Email
                        </label>

                        <input
                            id="email"
                            name="email"
                            type="email"
                            value={form.email}
                            onChange={handleChange}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="phone">
                            Phone
                        </label>

                        <input
                            id="phone"
                            name="phone"
                            type="tel"
                            placeholder="(000) 000-0000"
                            value={form.phone}
                            onChange={handleChange}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="birthday">
                            Birthday
                        </label>

                        <input
                            id="birthday"
                            name="birthday"
                            type="date"
                            value={form.birthday}
                            onChange={handleChange}
                        />
                    </div>

                </div>

                <div className="profile-divider" />

                <div className="profile-section-heading">
                    <h2>Address</h2>
                </div>

                <div className="profile-field profile-full-width">
                    <label htmlFor="street">
                        Street address
                    </label>

                    <input
                        id="street"
                        name="street"
                        placeholder="Street and number"
                        value={form.street}
                        onChange={handleChange}
                    />
                </div>

                <div className="profile-form-grid">

                    <div className="profile-field">
                        <label htmlFor="city">
                            City
                        </label>

                        <input
                            id="city"
                            name="city"
                            placeholder="City"
                            value={form.city}
                            onChange={handleChange}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="state">
                            State
                        </label>

                        <input
                            id="state"
                            name="state"
                            placeholder="State"
                            value={form.state}
                            onChange={handleChange}
                        />
                    </div>

                    <div className="profile-field">
                        <label htmlFor="zip">
                            ZIP code
                        </label>

                        <input
                            id="zip"
                            name="zip"
                            placeholder="00000"
                            value={form.zip}
                            onChange={handleChange}
                        />
                    </div>

                </div>

                <div className="profile-actions">

                    {savedMessage && (
                        <span className="profile-saved-message">
                            {savedMessage}
                        </span>
                    )}

                    <button
                        type="button"
                        className="profile-cancel-button"
                        onClick={handleCancel}
                    >
                        Cancel
                    </button>

                    <button
                        type="submit"
                        className="profile-save-button"
                    >
                        Save profile
                    </button>

                </div>

            </form>

        </div>
    )
}

export default Profile