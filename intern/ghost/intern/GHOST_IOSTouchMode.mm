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
static bool g_during_setup = false;

bool GHOST_IOSTouchMode_enabled()
{
  return [NSUserDefaults.standardUserDefaults boolForKey:GHOST_IOSTouchModeKey];
}

void GHOST_IOSTouchMode_setEnabled(const bool enabled)
{
  [NSUserDefaults.standardUserDefaults setBool:enabled forKey:GHOST_IOSTouchModeKey];
  [NSNotificationCenter.defaultCenter postNotificationName:GHOST_IOSTouchModeChanged object:nil];
}

void GHOST_IOSTouchMode_setDuringSetup(const bool during_setup)
{
  if (g_during_setup == during_setup) {
    return;
  }
  g_during_setup = during_setup;
  [NSNotificationCenter.defaultCenter postNotificationName:GHOST_IOSTouchModeChanged object:nil];
}

bool GHOST_IOSTouchMode_active()
{
  return g_during_setup || GHOST_IOSTouchMode_enabled();
}
