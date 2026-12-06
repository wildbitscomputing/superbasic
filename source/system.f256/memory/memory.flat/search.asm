; ************************************************************************************************
; ************************************************************************************************
;
;		Name:		search.asm
;		Purpose:	Find Line number >= XA
;		Created:	1st October 2022
;		Reviewed: 	23rd November 2022
;		Author:		Paul Robson (paul@robsons.org.uk)
;
; ************************************************************************************************
; ************************************************************************************************

		.section code

; ************************************************************************************************
;
;				Set codePtr -> Line Number >= XA ; set Carry if >=, set Z if found.
;		  If there is no larger number, codePtr points to EOS, carry clear, Z not known.
;
; ************************************************************************************************

MemorySearch:
		sta 	zTemp0 						; save line number in zTemp0
		stx 	zTemp0+1
		.cresetcodepointer 					; point to start of program memory
		;
		;		Search loop.
		;
_MTAXLoop:
		.cget0 								; get next line offset.
		clc
		beq 	_MTAXExit 					; reached end, exit with CC.

		ldy 	#1 							; calculate current line# - requested line#
		.cget
		sec
		sbc 	zTemp0
		sta 	zTemp1 						; save interim to set Z

		iny 								; do the MSB
		.cget
		sbc 	zTemp0+1
		ora 	zTemp1 						; will set Z if result is zero, doesn't affect carry flag

		beq 	_MTAXExit	 				; found so exit (CS will be set)
		bcs 	_MTAXExit 					; current > required, exit

		; inline first part of `cnextline`/`DoNextLine` to speed up the search
		; skip `clc`, carry is already clear here
		lda 	(codePtr)					; get current line length
		adc 	codePtr
		sta 	codePtr
		bcc 	_MTAXLoop
		jsr 	DoNextLineCarry
		bra 	_MTAXLoop

_MTAXExit:
		rts


		.send code

; ************************************************************************************************
;
;									Changes and Updates
;
; ************************************************************************************************
;
;		Date			Notes
;		==== 			=====
;
; ************************************************************************************************
