# FINAL_AI_ARCHITECTURE — architecture IA finale (4 déc. 2026)

## Chaîne complète

```
Drone (simulateur ROS 2)                       AppDrone (FastAPI + PostgreSQL)                     Utilisateurs
─────────────────────────                      ─────────────────────────────────                   ────────────
path_follower → capture_request                                                                      
per_waypoint_capture_node → RGB + profondeur                                                         
capture_validation_node (aucun modèle) ──►  photos acceptées (run/…, DataSum archive/…)            
  accusé /inspection/detections (vide)         │  SHA-256 vérifié                                   
                                               ▼                                                    
                                   Admin : « Analyse intelligente »                                  
                                   (sélection, mode, confirmation en masse)                          
                                               │                                                    
                                   File persistante ai_analysis_tasks                               
                                   (reprise, déduplication, idempotence)                             
                                               │  quota : RPM, ITPM, jetons/jour, requêtes/jour       
                                               ▼                                                    
                                   Groq qwen/qwen3.8-27b (pixels uniquement,                         
                                   schéma JSON strict, raisonnement masqué)                          
                                               │                                                    
                                   Validation Pydantic → ai_analysis_results / ai_findings          
                                   (candidats ; une erreur n'est jamais « aucun défaut »)            
                                               │                                                    
                                   Revue humaine : confirmer / écarter / reclasser /                 
                                   corriger la zone / ajouter                                        
                                               │ confirmation                                       
                                               ▼                                                    
                                   Anomalie (source ai_groq, brouillon,                              
                                   « Attribution à confirmer », 2D seulement)                        
                                               │                                                    
                                   Inspection validée → rapport PDF ───────────────►  Client        
                                               │                                         Technicien   
                                   Proposition de revisite (après le vol, ──► mission planifiée,     
                                   confirmation explicite)                    lancée manuellement    
```

## Principes

1. **Aucune inférence à bord** : le drone capture et valide l'exposition (vol stable, profondeur appariée, image exploitable) ; l'analyse a lieu après le vol.
2. **Fournisseur interchangeable** : l'interface `VisionProvider` isole Groq. Le modèle, le prompt, le prétraitement et le raisonnement entrent dans la clé de cache et sont enregistrés avec chaque résultat.
3. **Humain dans la boucle** : rien n'est publié automatiquement ; seule une anomalie confirmée par un administrateur atteint le rapport.
4. **Honnêteté des données** : pas de coordonnées inventées. Les boîtes sont normalisées, en 2D, et peuvent être `null`. La position 3D n'est donnée que si des données fiables existent. L'appartement reste « à confirmer ».
5. **Offre gratuite uniquement** : plafonds locaux sous les limites du fournisseur (200 000 jetons par jour, 7 000 jetons d'entrée par minute, 1 000 requêtes par jour), attente du quota et jamais de contournement.
6. **Historique préservé** : anomalies, poids et preuves YOLO conservés, avec leur provenance.

## Documents liés

FINAL_GROQ_INTEGRATION_REPORT.md (implémentation), FINAL_YOLO_REMOVAL_REPORT.md (simulateur), FINAL_AI_BENCHMARK_REPORT.md (qualité mesurée), FINAL_DEPENDENCY_SECURITY_REPORT.md.
