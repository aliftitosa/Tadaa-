"""What kind of garment is in a photo (F9). Used by `ml/notebooks/avatar/28_kenali_barang.ipynb`.

Photos: https://github.com/alexeygrigorev/clothing-dataset (CC0), clothes that people photographed at home, mostly on a floor or a
bed. That is what a scan looks like too. Its labels are coarser than the app needs: "Pants" can be jeans, and "Longsleeve" can be a
sweater. So about 1,000 photos got a finer label by eye (`FINER`). Where the eye was not sure, several kinds stay allowed, and the
loss only asks that one of them wins (`loss`).
"""
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image, ImageOps

# The names are those of `ItemKind.swift`; "lain" is clothing that the avatar cannot wear yet (dress, skirt, undershirt).
KINDS = ["kaos", "sweater", "kemeja", "jaket", "rompi", "celana", "jeans", "celana_olahraga", "sepatu", "topi", "lain"]
SIZE = 224

_LEGS = ["celana", "jeans", "celana_olahraga"]
_COARSE = {
    "T-Shirt": ["kaos"], "Polo": ["kaos"], "Shirt": ["kemeja"], "Blouse": ["kemeja", "kaos"], "Outwear": ["jaket"], "Blazer": ["jaket"],
    "Hoodie": ["sweater"], "Longsleeve": ["kaos", "sweater"], "Pants": _LEGS, "Shorts": _LEGS, "Shoes": ["sepatu"], "Hat": ["topi"],
    "Dress": ["lain"], "Skirt": ["lain"], "Undershirt": ["lain"], "Body": ["lain"], "Top": ["kaos", "lain"],
}
# Coarse label -> finer kind -> which photos of that label, counted in the order of images.csv. "" is not usable.
FINER = {
    "Pants": {
        "jeans":
            "1 2 3 9 11 12 13 14 15 18 20 25 26 32 33 37 41 42 44 47 54 59 62 68 71 74 79 81 82 84 87 90 93 94 95 101 103 105 "
            "111 113 116 119 122 124 128 129 133 139 141 142 146 151 153 161 163 168 171 172 186 189 194 202 203 209 213 214 "
            "218 224 229 244 246 257 259 261 270 272 274 276 280 281 287 288 293 294 295 298 303 305 306 307 310 315 317 321 "
            "322 323 325 330 346 350 351 353 354 360 364 366 367 368 369 370 371 376 382 385 389 390 392 393 397 400 403 406 "
            "407 409 411 412 413 416 418 419 420 423 424 432 433 434 447 449 452 453 455 459 462 466 467 468 469 473 474 479 "
            "480 482 483 484 488 493 494 502 506 507 511 512 516 517 518 519 520 522 525 526 528 531 533 534 535 536 537 538 "
            "542 543 544 545 546 549 551 552 554 558 560 562 565 569 570 574 575 577 578 579 580 581 583 585 589 590 593 681 "
            "686 689 ",
        "celana_olahraga":
            "0 8 16 19 21 24 27 28 31 34 40 43 45 48 50 51 53 55 57 64 66 67 72 76 78 98 100 104 108 110 112 114 117 118 120 "
            "125 135 140 147 148 155 158 159 160 162 166 175 176 179 180 181 182 183 185 192 195 196 197 201 204 205 212 215 "
            "219 220 222 223 228 234 236 238 239 268 304 309 311 312 318 319 326 331 336 339 340 344 349 355 358 361 365 372 "
            "375 379 388 408 415 422 426 442 448 461 463 464 470 471 472 476 481 497 500 515 521 524 527 532 541 553 556 559 "
            "571 591 592 599 605 608 615 617 618 619 620 621 624 628 630 631 634 635 638 640 641 645 647 654 656 657 660 661 "
            "670 671 672 677 682 684 690 ",
        "celana":
            "7 30 56 58 65 69 73 80 85 91 96 102 121 123 126 127 143 144 154 156 157 164 165 174 188 193 198 207 208 221 233 "
            "252 256 258 283 296 308 313 327 328 333 334 338 341 345 347 348 359 374 380 383 398 401 421 428 439 443 458 478 "
            "490 513 523 563 566 572 576 584 586 587 594 595 607 614 616 637 639 643 662 685 ",
        "":
            "271 ",
    },
    "Outwear": {
        "rompi":
            "72 73 75 80 85 105 106 108 110 113 119 127 130 145 146 151 161 170 172 173 179 193 205 207 211 213 215 221 225 "
            "226 230 233 234 235 237 240 259 265 266 268 280 281 286 310 ",
        "":
            "43 47 48 86 129 136 163 165 166 178 181 188 189 208 216 219 232 ",
    },
    "Longsleeve": {
        "sweater":
            "1 6 11 12 13 15 16 17 20 21 24 32 34 36 39 40 45 48 49 56 64 69 80 82 83 85 88 89 92 95 96 99 103 107 110 116 "
            "117 121 123 125 126 127 134 138 142 144 147 149 152 153 156 159 161 162 174 178 179 180 186 188 201 204 205 211 "
            "214 215 219 222 223 224 227 230 234 257 258 264 266 271 274 280 294 295 296 297 300 304 307 309 311 318 319 332 "
            "335 338 343 347 350 352 358 367 369 370 371 379 382 386 389 391 395 396 405 406 409 415 416 426 435 438 452 453 "
            "464 466 469 470 471 474 482 487 490 492 497 502 510 517 526 529 530 534 536 539 544 546 550 554 560 562 563 565 "
            "566 567 576 581 584 585 589 601 605 607 612 623 628 632 634 641 642 643 644 652 659 661 663 666 667 669 671 672 "
            "678 679 684 687 692 ",
        "jaket":
            "4 7 8 14 18 22 23 25 27 33 35 38 46 47 60 61 66 67 68 76 77 78 84 86 87 91 94 97 105 108 111 112 114 122 136 150 "
            "175 182 193 195 199 200 202 206 207 216 231 232 235 241 248 252 259 263 267 272 275 277 282 288 289 303 310 312 "
            "313 315 322 326 327 328 330 344 346 349 351 360 397 401 403 414 444 447 454 457 478 483 489 501 503 506 508 528 "
            "533 535 543 557 583 591 592 593 618 631 633 636 637 646 681 685 ",
        "kaos":
            "2 3 5 9 10 29 43 51 53 54 72 73 79 109 118 129 130 132 135 141 143 146 154 155 158 160 165 166 170 181 184 187 "
            "189 190 196 197 208 210 212 213 217 225 229 236 240 242 245 246 251 254 255 261 262 270 273 276 278 279 284 286 "
            "287 290 291 302 305 308 314 321 324 329 334 337 342 348 354 361 375 378 384 388 390 392 398 402 404 408 411 417 "
            "418 423 430 434 437 439 446 449 450 455 461 465 480 486 491 494 496 498 504 519 520 523 532 540 545 547 548 558 "
            "559 561 564 570 577 580 582 594 596 597 598 603 615 616 619 620 622 625 626 638 649 650 654 655 656 657 658 664 "
            "665 673 674 675 677 680 686 688 689 690 691 693 694 697 698 ",
        "":
            "52 55 102 124 ",
    },
    "Hoodie": {
        "jaket":
            "2 3 6 7 12 14 15 18 19 24 25 26 28 29 30 31 32 33 34 38 44 46 47 49 50 53 54 57 65 66 67 68 69 71 74 77 78 79 80 "
            "81 89 91 93 94 95 98 99 ",
    },
    "Shirt": {
        "jaket":
            "6 29 39 55 62 64 75 76 ",
    },
}


def table(folder: Path) -> pd.DataFrame:
    """One row per photo: `file`, `sender` (who took it) and `allowed`, the kinds it can be."""
    rows = pd.read_csv(folder / "images.csv").drop_duplicates("image")
    rows["file"] = [folder / "images" / f"{name}.jpg" for name in rows.image]
    rows = rows[[file.exists() for file in rows.file]].reset_index(drop=True)
    finer = {}
    for label, kinds in FINER.items():
        mine = rows.index[rows.label == label]
        for kind, numbers in kinds.items():
            finer.update({mine[int(k)]: [kind] if kind else None for k in numbers.split()})
    rows["allowed"] = [finer.get(k, _COARSE.get(label)) for k, label in enumerate(rows.label)]
    return rows[rows.allowed.notna()].rename(columns={"sender_id": "sender"})[["file", "sender", "label", "allowed"]].reset_index(drop=True)


def targets(rows: pd.DataFrame) -> torch.Tensor:
    """Photos x kinds: 1 where the kind is allowed."""
    return torch.tensor([[float(kind in allowed) for kind in KINDS] for allowed in rows.allowed])


def split(rows: pd.DataFrame, share: float = 0.2, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Row numbers to learn from and to test on. Nobody is in both: one person photographs all clothes on the same floor, and a
    model that knows the floor looks better than it is. Of many random splits, the one with the most even mix of kinds."""
    dice = np.random.default_rng(seed)
    wanted = targets(rows).numpy()
    wanted /= wanted.sum(1, keepdims=True)
    senders, mine = np.unique(rows.sender, return_inverse=True)
    parts = np.zeros((len(senders), len(KINDS)))
    np.add.at(parts, mine, wanted)
    best, found = np.inf, None
    for _ in range(3000):
        chosen = dice.random(len(senders)) < share
        off = np.abs(parts[chosen].sum(0) / parts.sum(0) - share).max()
        if off < best:
            best, found = off, chosen
    test = found[mine]
    return np.flatnonzero(~test), np.flatnonzero(test)


def square(picture: Image.Image, size: int = SIZE) -> Image.Image:
    """The whole photo in a square, grey around it. `ItemRecognizer.swift` does the same."""
    return ImageOps.pad(picture.convert("RGB"), (size, size), Image.Resampling.BICUBIC, color=(127, 127, 127))


def weights(goal: torch.Tensor) -> torch.Tensor:
    """Rare kinds count more, but not fully: a vest is not worth thirty shirts."""
    share = goal / goal.sum(1, keepdim=True)
    result = (share / share.sum(0).sqrt()).sum(1)
    return result / result.mean()


def loss(answer: torch.Tensor, goal: torch.Tensor, weight: torch.Tensor, smooth: float = 0.1) -> torch.Tensor:
    """Cross entropy in which any of the allowed kinds is right. `smooth` keeps the model from being too sure of itself."""
    chance = answer.log_softmax(1)
    right = torch.logsumexp(chance + torch.log(goal + 1e-9), 1)
    return (-((1 - smooth) * right + smooth * chance.mean(1)) * weight).mean()
