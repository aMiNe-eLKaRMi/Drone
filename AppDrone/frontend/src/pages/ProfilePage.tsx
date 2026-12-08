import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Copy,
  ExternalLink,
  KeyRound,
  LoaderCircle,
  Save,
  ShieldCheck,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { api, patch, post, setToken } from "../api";
import { ErrorState, PageHeader, Panel } from "../components";
import { useApp } from "../context";
import { dateFr, initials, label } from "../labels";
import type { Entity, User } from "../types";

export function ProfilePage() {
  const { user, updateUser, toast, version } = useApp();
  const [name, setName] = useState(user!.name);
  const [phone, setPhone] = useState(user!.phone);
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState("");
  const [links, setLinks] = useState<Entity[]>([]);
  const [dev, setDev] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  useEffect(() => {
    if (user!.role !== "admin") return;
    api<{ environment: string }>("/public-config")
      .then((config) => {
        if (config.environment === "development") {
          setDev(true);
          return api<Entity[]>("/auth/development-links").then(setLinks);
        }
      })
      .catch((e) => setError(e.message));
  }, [user, version]);
  async function profile(e: FormEvent) {
    e.preventDefault();
    setBusy("profile");
    try {
      const next = await patch<User>("/auth/me", { name, phone });
      updateUser(next);
      toast("Votre profil a été mis à jour.");
    } catch (err) {
      toast((err as Error).message, true);
    } finally {
      setBusy("");
    }
  }
  async function changePassword(e: FormEvent) {
    e.preventDefault();
    if (password !== confirm) {
      toast("Les mots de passe ne correspondent pas.", true);
      return;
    }
    setBusy("password");
    try {
      await post("/auth/change-password", {
        current_password: current,
        new_password: password,
      });
      setToken(null);
      updateUser(null);
      toast("Mot de passe modifié. Connectez-vous à nouveau.");
      navigate("/connexion");
    } catch (err) {
      toast((err as Error).message, true);
    } finally {
      setBusy("");
    }
  }
  return (
    <>
      <PageHeader
        eyebrow="MON ESPACE"
        title="Mon profil"
        description="Vos informations personnelles et la sécurité de votre compte."
      />
      <div className="profile-header">
        <span className="avatar profile-avatar">{initials(user!.name)}</span>
        <div>
          <h2>{user!.name}</h2>
          <p>{user!.email}</p>
        </div>
        <span className="role-chip">
          <ShieldCheck size={15} />
          {label(user!.role)}
        </span>
      </div>
      <div className="detail-grid">
        <Panel
          title="Informations personnelles"
          subtitle="L’email d’identification est géré par votre administrateur."
        >
          <form className="profile-form" onSubmit={profile}>
            <label>
              Nom complet
              <input
                value={name}
                required
                minLength={2}
                maxLength={120}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <label>
              Adresse email
              <input type="email" value={user!.email} disabled />
            </label>
            <label>
              Téléphone
              <input
                value={phone}
                maxLength={30}
                onChange={(e) => setPhone(e.target.value)}
              />
            </label>
            <button type="submit" className="btn btn-primary" disabled={!!busy}>
              {busy === "profile" ? (
                <LoaderCircle className="spin" size={17} />
              ) : (
                <Save size={17} />
              )}
              Enregistrer
            </button>
          </form>
        </Panel>
        <Panel
          title="Modifier mon mot de passe"
          subtitle="La modification vous déconnectera de toutes vos sessions."
        >
          <form className="profile-form" onSubmit={changePassword}>
            <label>
              Mot de passe actuel
              <input
                type="password"
                autoComplete="current-password"
                value={current}
                required
                maxLength={128}
                onChange={(e) => setCurrent(e.target.value)}
              />
            </label>
            <label>
              Nouveau mot de passe
              <input
                type="password"
                autoComplete="new-password"
                value={password}
                minLength={12}
                maxLength={128}
                required
                placeholder="12 caractères minimum"
                onChange={(e) => setPassword(e.target.value)}
              />
            </label>
            <label>
              Confirmer le nouveau mot de passe
              <input
                type="password"
                autoComplete="new-password"
                value={confirm}
                minLength={12}
                maxLength={128}
                required
                onChange={(e) => setConfirm(e.target.value)}
              />
            </label>
            <button type="submit" className="btn btn-secondary" disabled={!!busy}>
              {busy === "password" ? (
                <LoaderCircle className="spin" size={17} />
              ) : (
                <KeyRound size={17} />
              )}
              Modifier le mot de passe
            </button>
          </form>
        </Panel>
      </div>
      {dev && (
        <Panel
          title="Liens de développement"
          subtitle="Réservés à l’administrateur en environnement de développement. Aucun mot de passe n’est envoyé."
          className="section-spaced"
        >
          {error ? (
            <ErrorState message={error} />
          ) : links.length ? (
            <div className="development-links">
              {links.map((link) => (
                <div key={link.id}>
                  <div>
                    <strong>{link.email}</strong>
                    <p>
                      {link.purpose === "activation"
                        ? "Activation du compte"
                        : "Réinitialisation"}{" "}
                      · expire le{" "}
                      {dateFr(link.expires_at, {
                        day: "numeric",
                        month: "short",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </p>
                    <input
                      aria-label={`Lien pour ${link.email}`}
                      value={link.link}
                      readOnly
                    />
                  </div>
                  <button
                    className="icon-btn"
                    aria-label="Copier le lien"
                    onClick={() =>
                      navigator.clipboard
                        .writeText(link.link)
                        .then(() => toast("Lien copié."))
                        .catch(() =>
                          toast(
                            "Sélectionnez et copiez le lien dans le champ.",
                            true,
                          ),
                        )
                    }
                  >
                    <Copy size={18} />
                  </button>
                  <a
                    className="icon-btn"
                    aria-label="Ouvrir le lien"
                    href={link.link}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <ExternalLink size={18} />
                  </a>
                </div>
              ))}
            </div>
          ) : (
            <div className="inline-empty">
              Aucun lien actif. Les nouvelles invitations apparaîtront ici.
            </div>
          )}
        </Panel>
      )}
    </>
  );
}
