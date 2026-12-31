/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 */

#include "GHOST_IOSTouchMode.hh"

#import <Foundation/Foundation.h>

NSString *const GHOST_IOSTouchModeChanged = @"GHOST_IOSTouchModeChanged";

static NSString *const GHOST_IOSTouchModeKey = @"GHOST_IOSTouchMode";
static GHOST_IOSTouchModeButtonAt g_setup_button_at = nullptr;

bool GHOST_IOSTouchMode_enabled()
{
  return [NSUserDefaults.standardUserDefaults boolForKey:GHOST_IOSTouchModeKey];
}

void GHOST_IOSTouchMode_setEnabled(const bool enabled)
{
  [NSUserDefaults.standardUserDefaults setBool:enabled forKey:GHOST_IOSTouchModeKey];
  [NSNotificationCenter.defaultCenter postNotificationName:GHOST_IOSTouchModeChanged object:nil];
}

void GHOST_IOSTouchMode_setSetup(const GHOST_IOSTouchModeButtonAt button_at)
{
  g_setup_button_at = button_at;
}

bool GHOST_IOSTouchMode_duringSetup()
{
  return g_setup_button_at != nullptr;
}

bool GHOST_IOSTouchMode_tapsDirectly(const double x, const double y, const bool aimed)
{
  return GHOST_IOSTouchMode_duringSetup() && (!aimed || g_setup_button_at(x, y));
}
