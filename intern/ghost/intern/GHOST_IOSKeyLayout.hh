/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 * Hardware keyboard layouts: which Blender key a key's printed label stands for.
 */

#pragma once

#include "GHOST_Types.hh"

/** Keys whose label depends on the layout. Digits stay in place, as in GHOST_SystemCocoa.mm: a
 * French number row types `&` without Shift but still has to switch select modes. */
inline bool IOS_key_depends_on_layout(const GHOST_TKey position)
{
  if (position >= GHOST_kKeyA && position <= GHOST_kKeyZ) {
    return true;
  }
  switch (position) {
    case GHOST_kKeyUnknown: /* Keys a US keyboard does not have. */
    case GHOST_kKeyMinus:
    case GHOST_kKeyEqual:
    case GHOST_kKeyLeftBracket:
    case GHOST_kKeyRightBracket:
    case GHOST_kKeyBackslash:
    case GHOST_kKeySemicolon:
    case GHOST_kKeyQuote:
    case GHOST_kKeyAccentGrave:
    case GHOST_kKeyComma:
    case GHOST_kKeyPeriod:
    case GHOST_kKeySlash:
      return true;
    default:
      return false;
  }
}

/**
 * The key to report for a hardware key press.
 *
 * \param position: The key a US keyboard has in this position.
 * \param character: What the key types in the active layout without modifiers, or 0 if that is not
 * a single UTF-16 unit.
 * \return The key labelled `character`. Labels Blender has no key for, such as Cyrillic letters,
 * keep the US position so shortcuts stay reachable.
 */
inline GHOST_TKey IOS_key_from_layout(const GHOST_TKey position, const char16_t character)
{
  if (!IOS_key_depends_on_layout(position)) {
    return position;
  }
  if (character >= u'a' && character <= u'z') {
    return GHOST_TKey(GHOST_kKeyA + (character - u'a'));
  }
  if (character >= u'A' && character <= u'Z') {
    return GHOST_TKey(GHOST_kKeyA + (character - u'A'));
  }
  switch (character) {
    case u'-':
      return GHOST_kKeyMinus;
    case u'+':
      return GHOST_kKeyPlus;
    case u'=':
      return GHOST_kKeyEqual;
    case u',':
      return GHOST_kKeyComma;
    case u'.':
      return GHOST_kKeyPeriod;
    case u'/':
      return GHOST_kKeySlash;
    case u';':
      return GHOST_kKeySemicolon;
    case u'\'':
      return GHOST_kKeyQuote;
    case u'\\':
      return GHOST_kKeyBackslash;
    case u'[':
      return GHOST_kKeyLeftBracket;
    case u']':
      return GHOST_kKeyRightBracket;
    case u'`':
    case u'<': /* Same choice as GHOST_SystemCocoa.mm. */
      return GHOST_kKeyAccentGrave;
    default:
      return position;
  }
}
