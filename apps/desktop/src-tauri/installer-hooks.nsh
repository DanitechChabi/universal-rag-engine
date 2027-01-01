; Ragoria dans l'Explorateur de Windows (ADR-0095) : clic droit sur un document ou un dossier, et « Envoyer vers ».
; Aucun programme par défaut n'est changé : Ragoria s'ajoute aux menus, il ne remplace rien.
; Fichier en UTF-8 avec BOM : NSIS lirait sinon les accents dans la page de code de Windows.

!macro RAGORIA_VERBE CLE TEXTE
  WriteRegStr SHCTX "Software\Classes\${CLE}\shell\Ragoria" "MUIVerb" "${TEXTE}"
  WriteRegStr SHCTX "Software\Classes\${CLE}\shell\Ragoria" "Icon" "$\"$INSTDIR\${MAINBINARYNAME}.exe$\",0"
  WriteRegStr SHCTX "Software\Classes\${CLE}\shell\Ragoria" "MultiSelectModel" "Document"
  WriteRegStr SHCTX "Software\Classes\${CLE}\shell\Ragoria\command" "" "$\"$INSTDIR\${MAINBINARYNAME}.exe$\" $\"%1$\""
!macroend

!macro RAGORIA_OUBLI CLE
  DeleteRegKey SHCTX "Software\Classes\${CLE}\shell\Ragoria"
  DeleteRegKey /ifempty SHCTX "Software\Classes\${CLE}\shell"
  DeleteRegKey /ifempty SHCTX "Software\Classes\${CLE}"
!macroend

; Formats que Ragoria sait lire (même liste que le connecteur de dossiers, vérifiée par un test).
!macro RAGORIA_FORMATS ACTION
  !insertmacro ${ACTION} "SystemFileAssociations\.pdf"
  !insertmacro ${ACTION} "SystemFileAssociations\.docx"
  !insertmacro ${ACTION} "SystemFileAssociations\.doc"
  !insertmacro ${ACTION} "SystemFileAssociations\.xlsx"
  !insertmacro ${ACTION} "SystemFileAssociations\.xls"
  !insertmacro ${ACTION} "SystemFileAssociations\.pptx"
  !insertmacro ${ACTION} "SystemFileAssociations\.ppt"
  !insertmacro ${ACTION} "SystemFileAssociations\.txt"
  !insertmacro ${ACTION} "SystemFileAssociations\.csv"
  !insertmacro ${ACTION} "SystemFileAssociations\.rtf"
  !insertmacro ${ACTION} "SystemFileAssociations\.html"
  !insertmacro ${ACTION} "SystemFileAssociations\.htm"
  !insertmacro ${ACTION} "SystemFileAssociations\.png"
  !insertmacro ${ACTION} "SystemFileAssociations\.jpg"
  !insertmacro ${ACTION} "SystemFileAssociations\.jpeg"
  !insertmacro ${ACTION} "SystemFileAssociations\.tif"
  !insertmacro ${ACTION} "SystemFileAssociations\.tiff"
  !insertmacro ${ACTION} "SystemFileAssociations\.odt"
  !insertmacro ${ACTION} "SystemFileAssociations\.ods"
  !insertmacro ${ACTION} "SystemFileAssociations\.odp"
  !insertmacro ${ACTION} "SystemFileAssociations\.eml"
  !insertmacro ${ACTION} "SystemFileAssociations\.md"
!macroend

!macro RAGORIA_VERBE_DOCUMENT CLE
  !insertmacro RAGORIA_VERBE "${CLE}" "Demander à Ragoria"
!macroend

!macro NSIS_HOOK_POSTINSTALL
  !insertmacro RAGORIA_FORMATS RAGORIA_VERBE_DOCUMENT
  !insertmacro RAGORIA_VERBE "Directory" "Lire ce dossier avec Ragoria"
  CreateShortcut "$SENDTO\${PRODUCTNAME}.lnk" "$INSTDIR\${MAINBINARYNAME}.exe"
  ; L'Explorateur relit ses menus sans attendre la prochaine session (SHCNE_ASSOCCHANGED).
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro RAGORIA_FORMATS RAGORIA_OUBLI
  !insertmacro RAGORIA_OUBLI "Directory"
  Delete "$SENDTO\${PRODUCTNAME}.lnk"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
!macroend
