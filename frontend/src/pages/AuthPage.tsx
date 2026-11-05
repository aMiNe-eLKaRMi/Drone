import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Leaf,
  LoaderCircle,
  ShieldCheck,
} from "lucide-react";
import { Brand } from "../components";
import { useApp } from "../context";
import { api, post } from "../api";

export function AuthPage({
  mode = "login",
}: {
  mode?: "login" | "activate" | "request" | "reset";
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [demo, setDemo] = useState(false);
  const { login } = useApp();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  useEffect(() => {
    api<{ demo: boolean }>("/public-config")
      .then((c) => setDemo(c.demo))
      .catch(() => {});
  }, []);
  useEffect(() => {
    setError("");
    setSuccess("");
    setPassword("");
    setConfirm("");
  }, [mode]);
  const isPassword = mode === "activate" || mode === "reset";
  const title = {
    login: "Bienvenue chez vous.",
    activate: "Votre espace vous attend.",
    request: "Retrouvez votre accès.",
    reset: "Un nouveau départ.",
  }[mode];
  const description = {
    login: "Connectez-vous pour prendre soin de votre patrimoine.",
    activate: "Choisissez votre mot de passe pour activer votre compte.",
    request: "Indiquez l’email associé à votre compte.",
    reset: "Choisissez un nouveau mot de passe pour votre compte.",
  }[mode];
  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (isPassword && password !== confirm) {
      setError("Les deux mots de passe doivent être identiques.");
      return;
    }
    if (isPassword && !token) {
      setError(
        "Le lien d’activation ou de réinitialisation est incomplet. Contactez votre administrateur.",
      );
      return;
    }
    setBusy(true);
    try {
      if (mode === "login") {
        await login(email, password);
        navigate("/app");
      } else if (mode === "request") {
        const result = await post("/auth/reset-request", { email });
        setSuccess(result.message);
      } else {
        const result = await post(
          `/auth/${mode === "activate" ? "activate" : "reset"}`,
          { token, password },
        );
        setSuccess(result.message);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="auth-page">
      <aside className="auth-story">
        <Brand light />
        <div className="auth-story-content">
          <span className="story-tag">
            <Leaf size={15} /> L’immobilier, dans la durée.
          </span>
          <h1>
            Chaque adresse
            <br />
            mérite toute
            <br />
            votre attention<span>.</span>
          </h1>
          <p>
            Un espace commun pour suivre vos biens,
            <br />
            entretenir la confiance et voir plus loin.
          </p>
          <svg
            className="architecture"
            viewBox="0 0 440 240"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M10 230H430M55 230V88L165 34L273 88V230M165 34V230M273 230V126L355 86L410 113V230M355 86V230M55 113L165 59L273 113M55 153L165 99L273 153M55 193L165 139L273 193M273 153L355 113L410 140M273 193L355 153L410 180"
              stroke="currentColor"
            />
            <path
              d="M88 107V126M121 90V109M88 147V166M121 130V149M88 187V206M121 170V189M193 86V105M228 104V123M193 126V145M228 144V163M193 166V185M228 184V203"
              stroke="currentColor"
              strokeWidth="5"
            />
          </svg>
        </div>
        <div className="auth-story-footer">
          <span>GESTION IMMOBILIÈRE & MAINTENANCE</span>
          <span>Depuis le premier jour.</span>
        </div>
      </aside>
      <main className="auth-form-side">
        <div className="auth-mobile-brand">
          <Brand />
        </div>
        <div className="auth-form-box">
          <div className="auth-icon">
            <KeyRound size={23} />
          </div>
          <h2>{title}</h2>
          <p>{description}</p>
          {success ? (
            <div className="success-box">
              <CheckCircle2 size={25} />
              <p>{success}</p>
              <Link className="btn btn-primary" to="/connexion">
                Aller à la connexion <ArrowRight size={16} />
              </Link>
            </div>
          ) : (
            <form onSubmit={submit}>
              {(mode === "login" || mode === "request") && (
                <label>
                  Adresse email
                  <input
                    name="email"
                    type="email"
                    autoComplete="username"
                    placeholder="vous@exemple.ma"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </label>
              )}
              {mode !== "request" && (
                <label>
                  {isPassword ? "Votre nouveau mot de passe" : "Mot de passe"}
                  <div className="password-input">
                    <input
                      name="password"
                      type={visible ? "text" : "password"}
                      autoComplete={
                        isPassword ? "new-password" : "current-password"
                      }
                      placeholder={
                        isPassword
                          ? "12 caractères minimum"
                          : "Votre mot de passe"
                      }
                      minLength={isPassword ? 12 : 1}
                      maxLength={128}
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                    />
                    <button
                      type="button"
                      aria-label={
                        visible
                          ? "Masquer le mot de passe"
                          : "Afficher le mot de passe"
                      }
                      onClick={() => setVisible(!visible)}
                    >
                      {visible ? <EyeOff size={18} /> : <Eye size={18} />}
                    </button>
                  </div>
                </label>
              )}
              {isPassword && (
                <label>
                  Confirmer le mot de passe
                  <input
                    type="password"
                    autoComplete="new-password"
                    required
                    minLength={12}
                    maxLength={128}
                    value={confirm}
                    onChange={(e) => setConfirm(e.target.value)}
                  />
                </label>
              )}
              {mode === "login" && (
                <Link className="forgot-link" to="/mot-de-passe-oublie">
                  Mot de passe oublié ?
                </Link>
              )}
              {error && (
                <div className="form-error" role="alert">
                  {error}
                </div>
              )}
              <button className="btn btn-primary auth-submit" disabled={busy}>
                {busy ? (
                  <LoaderCircle className="spin" size={18} />
                ) : (
                  <>
                    {mode === "login"
                      ? "Se connecter"
                      : mode === "request"
                        ? "Préparer le lien"
                        : "Enregistrer mon mot de passe"}
                    <ArrowRight size={17} />
                  </>
                )}
              </button>
            </form>
          )}
          {mode === "login" && demo && (
            <div className="demo-login">
              <span>EXPLORER LA DÉMONSTRATION</span>
              <div>
                {[
                  ["Administrateur", "admin"],
                  ["Client", "yasmine"],
                  ["Technicien", "amine"],
                ].map(([title, name]) => (
                  <button
                    key={name}
                    type="button"
                    onClick={() => {
                      setEmail(`${name}@residia.demo`);
                      setPassword("DemoResidia2026!");
                      setError("");
                    }}
                  >
                    {title}
                  </button>
                ))}
              </div>
              <p>
                Comptes fictifs · Mot de passe : <code>DemoResidia2026!</code>
              </p>
            </div>
          )}
          {mode !== "login" && (
            <Link to="/connexion" className="back-login">
              Revenir à la connexion
            </Link>
          )}
          <div className="auth-secure">
            <ShieldCheck size={16} />
            <span>Un accès personnel. Des informations protégées.</span>
          </div>
        </div>
        <footer className="auth-copyright">
          © {new Date().getFullYear()} Résidia · Votre patrimoine, en confiance.
        </footer>
      </main>
    </div>
  );
}
