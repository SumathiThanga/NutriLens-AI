
import { useAuth } from 'react-oidc-context'
import './AuthGate.css'

export default function AuthGate({ children }) {

  const auth = useAuth()

  if (auth.isLoading || auth.activeNavigator) {
    return (
      <div className="auth-container">
        <div className="auth-card">
          <div className="auth-spinner" />
          <h2>NutriLens AI</h2>
          <p>Checking your session...</p>
        </div>
      </div>
    )
  }

  if (auth.error) {
    return (
      <div className="auth-container">
        <div className="auth-card">
          <h2>NutriLens AI</h2>

          <p className="auth-error">
            Unable to complete authentication.
            Please try signing in again.
          </p>

          <button
            className="auth-button"
            onClick={() => auth.signinRedirect()}
          >
            Try again
          </button>
        </div>
      </div>
    )
  }

  if (!auth.isAuthenticated) {
    return (
      <div className="auth-container">
        <div className="auth-card">

          <div className="auth-logo">🌿</div>

          <h1>NutriLens AI</h1>

          <p className="auth-subtitle">
            Know what is in your food.
          </p>

          <p className="auth-description">
            Discover ingredients, understand nutrition
            and make informed food choices.
          </p>

          <button
            className="auth-button"
            onClick={() => auth.signinRedirect()}
          >
            Sign in / Create account
          </button>

          <p className="auth-footer">
            Secure authentication powered by Amazon Cognito
          </p>

        </div>
      </div>
    )
  }

  return children
}
