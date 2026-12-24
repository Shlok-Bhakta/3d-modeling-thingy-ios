/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 */

#include "GHOST_IOSTouchMode.hh"

#import <Foundation/Foundation.h>

static NSString *const GHOST_IOSTouchModeKey = @"GHOST_IOSTouchMode";

bool GHOST_IOSTouchMode_enabled()
{
  return [NSUserDefaults.standardUserDefaults boolForKey:GHOST_IOSTouchModeKey];
}

void GHOST_IOSTouchMode_setEnabled(const bool enabled)
{
  [NSUserDefaults.standardUserDefaults setBool:enabled forKey:GHOST_IOSTouchModeKey];
}
