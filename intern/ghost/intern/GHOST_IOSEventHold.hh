/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup GHOST
 */

#pragma once

#include <deque>
#include <utility>

/**
 * A mouse always passes over a button before it presses it. A finger jumps there, so its move and
 * press reach Blender together. Blender then uses the move to leave the button of the previous
 * tap, only highlights the new one on its next pass, and the press between them hits nothing.
 *
 * Hold everything that follows such a jump, in order, until Blender has handled the jump once.
 */
template<typename Event> class GHOST_IOSEventHold {
 public:
  bool holding() const
  {
    return passes_ > 0;
  }

  void add(Event event)
  {
    held_.push_back({std::move(event), false});
  }

  /** The event that was just sent, or just added when already holding, was a jump. */
  void jumped()
  {
    if (!holding()) {
      /* The next pass handles the jump, the one after it may handle the rest. */
      passes_ = 2;
    }
    else if (!held_.empty()) {
      held_.back().jump = true;
    }
  }

  /** Call at the start of every event pass. Returns true when it sent anything. */
  template<typename Send> bool nextPass(Send send)
  {
    if (passes_ == 0 || --passes_ > 0) {
      return false;
    }
    bool sent = false;
    while (!held_.empty()) {
      Held held = std::move(held_.front());
      held_.pop_front();
      send(std::move(held.event));
      sent = true;
      if (held.jump) {
        passes_ = 1;
        break;
      }
    }
    return sent;
  }

  template<typename Predicate> void removeIf(Predicate predicate)
  {
    for (auto it = held_.begin(); it != held_.end();) {
      it = predicate(it->event) ? held_.erase(it) : it + 1;
    }
  }

 private:
  struct Held {
    Event event;
    bool jump;
  };

  std::deque<Held> held_;
  int passes_ = 0;
};
