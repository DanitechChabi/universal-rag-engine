/*
 * Mode hébergé (ADR-0045) : PostgreSQL chez un hébergeur qui exécute l'image comme « root »
 * dans un espace d'utilisateurs isolé, sans pouvoir changer d'utilisateur (setresuid refusé).
 *
 * PostgreSQL refuse de démarrer sous l'identifiant 0 et exige que le dossier de données appartienne
 * à l'utilisateur qui le lance. Chargée par LD_PRELOAD pour initdb, pg_ctl, postgres et pg_dump
 * seulement, cette bibliothèque leur présente l'identifiant 0 comme l'utilisateur « daemon » (1),
 * aussi bien pour le processus que pour les fichiers qu'il possède. Aucun droit n'est gagné : le
 * processus reste celui que l'hébergeur a lancé, confiné par lui. Sans effet si l'identifiant réel
 * n'est pas 0. N'est utilisée que si le point d'entrée n'a pas pu abandonner les droits root.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <unistd.h>

#define FAUX 1

static int racine(void) { return syscall(SYS_geteuid) == 0; }

uid_t geteuid(void) { uid_t u = syscall(SYS_geteuid); return u == 0 ? FAUX : u; }
uid_t getuid(void) { uid_t u = syscall(SYS_getuid); return u == 0 ? FAUX : u; }

#define CORRIGER(st) do { if (racine() && (st)->st_uid == 0) (st)->st_uid = FAUX; } while (0)

#define ENVELOPPE(nom, proto, appel)                                   \
    int nom proto {                                                    \
        static int (*vrai) proto;                                      \
        if (!vrai) vrai = dlsym(RTLD_NEXT, #nom);                      \
        int r = vrai appel;                                            \
        if (r == 0) CORRIGER(st);                                      \
        return r;                                                      \
    }

ENVELOPPE(stat, (const char *p, struct stat *st), (p, st))
ENVELOPPE(lstat, (const char *p, struct stat *st), (p, st))
ENVELOPPE(fstat, (int fd, struct stat *st), (fd, st))
ENVELOPPE(fstatat, (int d, const char *p, struct stat *st, int f), (d, p, st, f))
ENVELOPPE(stat64, (const char *p, struct stat64 *st), (p, st))
ENVELOPPE(lstat64, (const char *p, struct stat64 *st), (p, st))
ENVELOPPE(fstat64, (int fd, struct stat64 *st), (fd, st))
ENVELOPPE(fstatat64, (int d, const char *p, struct stat64 *st, int f), (d, p, st, f))
