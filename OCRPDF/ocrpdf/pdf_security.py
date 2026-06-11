import os
import logging
import pikepdf

def is_pdf_user_locked(pdf_path: str) -> bool:
    """
    Returns True if the PDF is encrypted and requires a user/owner password.
    We do NOT prompt; caller decides to skip or copy-through.
    """
    try:
        with pikepdf.open(pdf_path):
            return False
    except pikepdf.PasswordError:
        logging.info(f"PDF is encrypted (user-locked): {pdf_path}")
        return True
    except Exception as e:
        logging.error(f"Error checking encryption for {pdf_path}: {e}")
        # Be conservative: treat as locked so we don't break
        return True

def _get_pdf_root(pdf) -> dict:
    """Return PDF catalog dictionary across pikepdf versions.

    Newer pikepdf exposes `pdf.root`; older versions require accessing
    `pdf.trailer['/Root']`. This helper normalizes both forms.
    """
    try:
        return pdf.root  # newer pikepdf
    except AttributeError:
        return pdf.trailer['/Root']  # older pikepdf

def has_restrictions_no_password(pdf_path: str) -> bool:
    """
    Returns True if the PDF imposes restrictions via catalog/DocMDP
    (without encryption). If the file is encrypted, returns False (we skip).
    """
    try:
        with pikepdf.open(pdf_path) as pdf:
            root = _get_pdf_root(pdf)

            # Adobe Usage Rights / Permissions catalog entry
            if '/Perms' in root:
                return True

            # DocMDP certification via signature reference
            af = root.get('/AcroForm', None)
            if not af:
                return False
            fields = af.get('/Fields', pikepdf.Array())
            for fld in fields:
                try:
                    sig = fld.get('/V', None) or fld.get('/DV', None)
                    if not sig:
                        continue
                    refs = sig.get('/Reference', None)
                    if not refs:
                        continue
                    for ref in refs:
                        try:
                            tm = ref.get('/TransformMethod', None)
                        except Exception:
                            tm = None
                        # compare either Name object or string form
                        if tm == pikepdf.Name('/DocMDP') or str(tm) == '/DocMDP':
                            return True
                except Exception:
                    continue
            return False
    except pikepdf.PasswordError:
        # user-locked: we leave it as-is, so "no removable restrictions"
        logging.info(f"Encrypted (user-locked): {pdf_path}")
        return False
    except Exception as e:
        logging.warning(f"Restriction detection failed for {pdf_path}: {e}")
        return False

def strip_restrictions_inplace(pdf_path: str) -> bool:
    """
    Removes /Perms and DocMDP references. Does NOT prompt for passwords.
    Saves back unencrypted to the same path. Returns True if a rewrite occurred.
    """
    try:
        with pikepdf.open(pdf_path) as pdf:
            root = _get_pdf_root(pdf)
            changed = False

            # /Perms entfernen (Adobe Usage Rights / Zertifikats-Policies)
            if '/Perms' in root:
                try:
                    del root['/Perms']
                    changed = True
                    logging.info(f"Removed /Perms in: {os.path.basename(pdf_path)}")
                except Exception as e:
                    logging.warning(f"Could not remove /Perms: {e}")

            # DocMDP-References in Signaturen entfernen (kann Signaturen ungültig machen)
            af = root.get('/AcroForm', None)
            if af:
                fields = af.get('/Fields', pikepdf.Array())
                for fld in list(fields):
                    try:
                        sig = fld.get('/V', None) or fld.get('/DV', None)
                        if not sig or '/Reference' not in sig:
                            continue
                        oldrefs = sig['/Reference']
                        newrefs = pikepdf.Array(
                            r for r in oldrefs
                            if r.get('/TransformMethod', None) != pikepdf.Name('/DocMDP')
                        )
                        if len(newrefs) != len(oldrefs):
                            sig['/Reference'] = newrefs
                            changed = True
                    except Exception:
                        continue

            if changed:
                # unverschlüsselt speichern; kein Linearize -> sparsamer
                pdf.save(pdf_path, encryption=None)
                return True
            return False
    except pikepdf.PasswordError:
        # user-locked: skip
        return False
    except Exception as e:
        logging.error(f"Failed to strip restrictions from {pdf_path}: {e}")
        return False
