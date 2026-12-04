
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { AuthProvider } from 'react-oidc-context'
import './index.css'
import App from './App.jsx'
import AuthGate from './AuthGate.jsx'

const cognitoAuthConfig = {
  authority: import.meta.env.VITE_COGNITO_AUTHORITY,

  client_id: import.meta.env.VITE_COGNITO_CLIENT_ID,

  redirect_uri: import.meta.env.VITE_COGNITO_REDIRECT_URI,

  response_type: 'code',

  scope: import.meta.env.VITE_COGNITO_SCOPE || 'openid email',

  onSigninCallback: () => {
    window.history.replaceState(
      {},
      document.title,
      window.location.pathname
    )
  }
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <AuthProvider {...cognitoAuthConfig}>
      <AuthGate>
        <App />
      </AuthGate>
    </AuthProvider>
  </StrictMode>,
)
