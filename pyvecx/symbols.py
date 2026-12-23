# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Names of addresses on the Vectrex, for the debugger.

The names of the ROM routines and RAM variables are the common names from
VECTREX.I by Bruce Tomlin, so they match existing documentation.
"""

_LIST = """
C800=Vec_Snd_Shadow C80F=Vec_Btn_State C810=Vec_Prev_Btns C811=Vec_Buttons
C812=Vec_Button_1_1 C813=Vec_Button_1_2 C814=Vec_Button_1_3
C815=Vec_Button_1_4 C816=Vec_Button_2_1 C817=Vec_Button_2_2
C818=Vec_Button_2_3 C819=Vec_Button_2_4 C81A=Vec_Joy_Resltn C81B=Vec_Joy_1_X
C81C=Vec_Joy_1_Y C81D=Vec_Joy_2_X C81E=Vec_Joy_2_Y C81F=Vec_Joy_Mux
C820=Vec_Joy_Mux_1_Y C821=Vec_Joy_Mux_2_X C822=Vec_Joy_Mux_2_Y
C823=Vec_Misc_Count C824=Vec_0Ref_Enable C825=Vec_Loop_Count
C827=Vec_Brightness C828=Vec_Dot_Dwell C829=Vec_Pattern C82A=Vec_Text_HW
C82B=Vec_Text_Width C82C=Vec_Str_Ptr C82E=Vec_Counters C82F=Vec_Counter_2
C830=Vec_Counter_3 C831=Vec_Counter_4 C832=Vec_Counter_5 C833=Vec_Counter_6
C834=Vec_RiseRun_Tmp C836=Vec_Angle C837=Vec_Run_Index C839=Vec_Rise_Index
C83B=Vec_RiseRun_Len C83D=Vec_Rfrsh C83E=Vec_Rfrsh_hi C83F=Vec_Music_Work
C842=Vec_Music_Wk_A C845=Vec_Music_Wk_7 C846=Vec_Music_Wk_6
C847=Vec_Music_Wk_5 C84B=Vec_Music_Wk_1 C84D=Vec_Freq_Table
C84F=Vec_Max_Players C850=Vec_Max_Games C851=Vec_Twang_Table
C853=Vec_Music_Ptr C854=Vec_Expl_Chans C855=Vec_Music_Chan C856=Vec_Music_Flag
C857=Vec_Duration C858=Vec_Music_Twang C859=Vec_Expl_2 C85A=Vec_Expl_3
C85B=Vec_Expl_4 C85C=Vec_Expl_Chan C85D=Vec_Expl_ChanB C85E=Vec_ADSR_Timers
C861=Vec_Music_Freq C867=Vec_Expl_Flag C877=Vec_Expl_Timer
C879=Vec_Num_Players C87A=Vec_Num_Game C87B=Vec_Seed_Ptr C87D=Vec_Random_Seed
CBEA=Vec_Default_Stk CBEB=Vec_High_Score CBF2=Vec_SWI3_Vector
CBF5=Vec_FIRQ_Vector CBF8=Vec_IRQ_Vector CBFB=Vec_SWI_Vector
CBFE=Vec_Cold_Flag D000=VIA_port_b D001=VIA_port_a D002=VIA_DDR_b
D003=VIA_DDR_a D004=VIA_t1_cnt_lo D005=VIA_t1_cnt_hi D006=VIA_t1_lch_lo
D007=VIA_t1_lch_hi D008=VIA_t2_lo D009=VIA_t2_hi D00A=VIA_shift_reg
D00B=VIA_aux_cntl D00C=VIA_cntl D00D=VIA_int_flags D00E=VIA_int_enable
D00F=VIA_port_a_nohs F000=Cold_Start F06C=Warm_Start F14C=Init_VIA
F164=Init_OS_RAM F18B=Init_OS F192=Wait_Recal F1A2=Set_Refresh F1AA=DP_to_D0
F1AF=DP_to_C8 F1B4=Read_Btns_Mask F1BA=Read_Btns F1F5=Joy_Analog
F1F8=Joy_Digital F256=Sound_Byte F259=Sound_Byte_x F25B=Sound_Byte_raw
F272=Clear_Sound F27D=Sound_Bytes F284=Sound_Bytes_x F289=Do_Sound
F28C=Do_Sound_x F29D=Intensity_1F F2A1=Intensity_3F F2A5=Intensity_5F
F2A9=Intensity_7F F2AB=Intensity_a F2BE=Dot_ix_b F2C1=Dot_ix F2C3=Dot_d
F2C5=Dot_here F2D5=Dot_List F2DE=Dot_List_Reset F2E6=Recalibrate
F2F2=Moveto_x_7F F2FC=Moveto_d_7F F308=Moveto_ix_FF F30C=Moveto_ix_7F
F30E=Moveto_ix_a F310=Moveto_ix F312=Moveto_d F34A=Reset0Ref_D0 F34F=Check0Ref
F354=Reset0Ref F35B=Reset_Pen F36B=Reset0Int F373=Print_Str_hwyx
F378=Print_Str_yx F37A=Print_Str_d F385=Print_List_hw F38A=Print_List
F38C=Print_List_chk F391=Print_Ships_x F393=Print_Ships F3AD=Mov_Draw_VLc_a
F3B1=Mov_Draw_VL_b F3B5=Mov_Draw_VLcs F3B7=Mov_Draw_VL_ab F3B9=Mov_Draw_VL_a
F3BC=Mov_Draw_VL F3BE=Mov_Draw_VL_d F3CE=Draw_VLc F3D2=Draw_VL_b
F3D6=Draw_VLcs F3D8=Draw_VL_ab F3DA=Draw_VL_a F3DD=Draw_VL F3DF=Draw_Line_d
F404=Draw_VLp_FF F408=Draw_VLp_7F F40C=Draw_VLp_scale F40E=Draw_VLp_b
F410=Draw_VLp F434=Draw_Pat_VL_a F437=Draw_Pat_VL F439=Draw_Pat_VL_d
F46E=Draw_VL_mode F495=Print_Str F511=Random_3 F517=Random F533=Init_Music_Buf
F53F=Clear_x_b F542=Clear_C8_RAM F545=Clear_x_256 F548=Clear_x_d
F550=Clear_x_b_80 F552=Clear_x_b_a F55A=Dec_3_Counters F55E=Dec_6_Counters
F563=Dec_Counters F56D=Delay_3 F571=Delay_2 F575=Delay_1 F579=Delay_0
F57A=Delay_b F57D=Delay_RTS F57E=Bitmask_a F584=Abs_a_b F58B=Abs_b
F593=Rise_Run_Angle F5D9=Get_Rise_Idx F5DB=Get_Run_Idx F5EF=Get_Rise_Run
F5FF=Rise_Run_X F601=Rise_Run_Y F603=Rise_Run_Len F610=Rot_VL_ab F616=Rot_VL
F61F=Rot_VL_Mode F62B=Rot_VL_M_dft F65B=Xform_Run_a F65D=Xform_Run
F661=Xform_Rise_a F663=Xform_Rise F67F=Move_Mem_a_1 F683=Move_Mem_a
F687=Init_Music_chk F68D=Init_Music F692=Init_Music_x F7A9=Select_Game
F84F=Clear_Score F85E=Add_Score_a F87C=Add_Score_d F8B7=Strip_Zeros
F8C7=Compare_Score F8D8=New_High_Score F8E5=Obj_Will_Hit_u F8F3=Obj_Will_Hit
F8FF=Obj_Hit F92E=Explosion_Snd F9F4=Char_Table FBD4=Char_Table_End
FD0D=music1 FD1D=music2 FD81=music3 FDD3=music4 FE38=music5 FE76=music6
FEC6=music7 FEF8=music8 FF26=music9 FF44=musica FF62=musicb FF7A=musicc
FF8F=musicd FF9F=Draw_Grid_VL
"""

NAMES = {int(entry[:4], 16): entry[5:] for entry in _LIST.split()}
ADDRESSES = {name.lower(): address for address, name in NAMES.items()}


def parse(text):
    """Turn "C825", "$C825" or a name into an address, or raise ValueError."""
    text = text.strip()
    if text.lower() in ADDRESSES:
        return ADDRESSES[text.lower()]
    value = int(text.lstrip("$"), 16)
    if not 0 <= value <= 0xFFFF:
        raise ValueError("address out of range")
    return value
